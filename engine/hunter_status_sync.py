# Dosya: engine/hunter_status_sync.py
from pathlib import Path
from config import DB_PATH
from db.database import get_connection

XP_PER_LEVEL = 25.0


def compute_level_and_rank(total_xp: float) -> tuple[int, str, float, float, float]:
    """
    Toplam XP'ye göre (level, rank, xp_in_level, xp_for_next_level, progress_0_to_1) döner.
    """
    safe_xp = max(0.0, float(total_xp or 0.0))
    level = int(safe_xp // XP_PER_LEVEL) + 1
    xp_in_level = round(safe_xp % XP_PER_LEVEL, 2)
    xp_for_next_level = XP_PER_LEVEL
    progress = round(min(1.0, max(0.0, xp_in_level / XP_PER_LEVEL)), 4)

    if safe_xp >= 1700.0:
        rank = "S"
    elif safe_xp >= 900.0:
        rank = "A"
    elif safe_xp >= 450.0:
        rank = "B"
    elif safe_xp >= 200.0:
        rank = "C"
    elif safe_xp >= 100.0:
        rank = "D"
    else:
        rank = "E"

    return level, rank, xp_in_level, xp_for_next_level, progress


def _ensure_hunter_status_table(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS hunter_status (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            total_xp INTEGER NOT NULL DEFAULT 0,
            level INTEGER NOT NULL DEFAULT 1,
            rank TEXT NOT NULL DEFAULT 'E'
        );
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO hunter_status (id, total_xp, level, rank)
        VALUES (1, 0, 1, 'E');
        """
    )


def _sum_xp_events_if_present(conn) -> float | None:
    """Eğer xp_events tablosu varsa toplam kazanılan XP'yi döner; yoksa None döner."""
    tbl = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='xp_events';"
    ).fetchone()
    if not tbl:
        return None

    cols = {r[1] for r in conn.execute("PRAGMA table_info(xp_events);").fetchall()}
    xp_col = None
    for cand in ("awarded_xp", "xp_delta", "xp", "amount"):
        if cand in cols:
            xp_col = cand
            break

    if not xp_col:
        return None

    row = conn.execute(f"SELECT COALESCE(SUM({xp_col}), 0) FROM xp_events;").fetchone()
    return float(row[0] or 0.0) if row else 0.0


def sync_and_get_hunter_status(db_path: Path = DB_PATH) -> dict:
    """
    `xp_events` varsa `hunter_status.total_xp` ile eşitler, `level` ve `rank` sütunlarını
    günceller ve `hunter_status` tablosundaki güncel durumu sözlük olarak döner.
    """
    with get_connection(db_path) as conn:
        _ensure_hunter_status_table(conn)

        current_row = conn.execute(
            "SELECT total_xp, level, rank FROM hunter_status WHERE id = 1;"
        ).fetchone()
        db_xp = float(current_row[0] or 0.0) if current_row else 0.0

        events_xp = _sum_xp_events_if_present(conn)
        # xp_events tablosunda kayıt varsa ve hunter_status 0 ise (veya eşit değilse) senkronize et
        if events_xp is not None and events_xp > 0 and abs(events_xp - db_xp) > 1e-6:
            final_xp = events_xp
        else:
            final_xp = db_xp

        level, rank, xp_in_level, xp_for_next_level, progress = compute_level_and_rank(final_xp)
        stored_xp_int = int(round(final_xp))

        conn.execute(
            """
            UPDATE hunter_status
            SET total_xp = ?,
                level = ?,
                rank = ?
            WHERE id = 1;
            """,
            (stored_xp_int, level, rank),
        )
        conn.commit()

        row_after = conn.execute(
            "SELECT id, total_xp, level, rank FROM hunter_status WHERE id = 1;"
        ).fetchone()

    total_xp_val = float(row_after[1] or 0.0) if row_after else final_xp
    level_val = int(row_after[2] or level) if row_after else level
    rank_val = str(row_after[3] or rank) if row_after else rank

    return {
        "id": 1,
        "total_xp": total_xp_val,
        "level": level_val,
        "rank": rank_val,
        "xp_in_level": xp_in_level,
        "xp_for_next_level": xp_for_next_level,
        "progress": progress,
    }


def add_xp_and_sync_status(delta_xp: float, db_path: Path = DB_PATH) -> dict:
    """
    Doğrudan `hunter_status.total_xp` değerini artırır, `level` ve `rank` değerlerini
    yeniden hesaplayıp kaydeder ve güncel `hunter_status` kaydını döner.
    """
    inc = max(0.0, float(delta_xp or 0.0))
    with get_connection(db_path) as conn:
        _ensure_hunter_status_table(conn)
        row = conn.execute("SELECT total_xp FROM hunter_status WHERE id = 1;").fetchone()
        prev_xp = float(row[0] or 0.0) if row else 0.0
        new_xp = prev_xp + inc
        level, rank, _xi, _xn, _pr = compute_level_and_rank(new_xp)

        conn.execute(
            """
            UPDATE hunter_status
            SET total_xp = ?,
                level = ?,
                rank = ?
            WHERE id = 1;
            """,
            (int(round(new_xp)), level, rank),
        )
        conn.commit()

    return sync_and_get_hunter_status(db_path=db_path)

def apply_xp_delta(xp_amount: float, db_path: Path = DB_PATH) -> dict:
  """
    Görev, ders çalışma veya diğer kaynaklardan kazanılan XP'yi doğrudan
    `hunter_status.total_xp` üzerine ekler, `level` ve `rank` sütunlarını günceller
    ve güncel `hunter_status` kaydını döner.
    """
  delta = max(0.0, float(xp_amount or 0.0))
  with get_connection(db_path) as conn:
    _ensure_hunter_status_table(conn)
    row = conn.execute(
        "SELECT total_xp FROM hunter_status WHERE id = 1;"
    ).fetchone()
    current_xp = float(row[0] or 0.0) if row else 0.0
    updated_xp = current_xp + delta

    level, rank, _xp_in, _xp_next, _prog = compute_level_and_rank(updated_xp)
    conn.execute(
        """
            UPDATE hunter_status
            SET total_xp = ?,
                level = ?,
                rank = ?
            WHERE id = 1;
            """,
        (int(round(updated_xp)), level, rank),
    )
    conn.commit()

  return sync_and_get_hunter_status(db_path=db_path)