from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from config import DB_PATH, RANK_THRESHOLDS
from db.database import get_connection


def xp_required_for_level(level: int) -> int:
    """Belirtilen 'level' seviyesinden bir sonraki seviyeye geçmek için gereken XP."""
    if level < 1:
        raise ValueError("Seviye en az 1 olmalıdır.")
    return 100 + 25 * (level - 1)


def calculate_level_from_total_xp(total_xp: int) -> tuple[int, int, int]:
    """
    Toplam XP'den mevcut seviye, mevcut seviye içi birikmiş XP ve
    sonraki seviye için gereken toplam XP değerini döndürür:
    (level, xp_into_current_level, xp_needed_for_next_level)
    """
    if total_xp < 0:
        raise ValueError("Toplam XP negatif olamaz.")

    level = 1
    remaining_xp = total_xp

    while True:
        needed = xp_required_for_level(level)
        if remaining_xp >= needed:
            remaining_xp -= needed
            level += 1
        else:
            return level, remaining_xp, needed


def determine_rank_for_level(level: int) -> str:
    """Seviyeye göre Solo Leveling avcı rütbesini (E -> S) döndürür."""
    if level < 1:
        raise ValueError("Seviye en az 1 olmalıdır.")

    for rank, min_lvl, max_lvl in RANK_THRESHOLDS:
        if max_lvl is None and level >= min_lvl:
            return rank
        if max_lvl is not None and min_lvl <= level <= max_lvl:
            return rank

    return "E"


def grant_quest_xp(
    quest_id: int,
    xp_amount: int,
    db_path: Path = DB_PATH,
    created_at: str | None = None,
) -> dict:
    """
    Tamamlanan bir görev için XP'yi yalnızca bir kez, tek transaction içinde verir
    ve hunter_status satırını günceller.
    """
    if xp_amount < 0:
        raise ValueError("XP ödülü negatif olamaz.")

    timestamp = created_at or datetime.now(timezone.utc).isoformat()

    with get_connection(db_path) as conn:
        # Görevin varlığını ve tamamlanma durumunu kontrol et
        quest_row = conn.execute(
            """
            SELECT id, is_completed, xp_awarded
            FROM daily_quests
            WHERE id = ?;
            """,
            (quest_id,),
        ).fetchone()

        if quest_row is None:
            raise ValueError(f"Görev bulunamadı: quest_id={quest_id}")

        if int(quest_row["is_completed"]) != 1:
            raise ValueError("Tamamlanmamış görev için XP verilemez.")

        # Zaten işlem kaydı varsa mükerrer XP verme
        existing_tx = conn.execute(
            "SELECT id, amount FROM xp_transactions WHERE quest_id = ?;",
            (quest_id,),
        ).fetchone()
        if existing_tx is not None or int(quest_row["xp_awarded"]) == 1:
            status_row = conn.execute(
                "SELECT total_xp, level, rank FROM hunter_status WHERE id = 1;"
            ).fetchone()
            return {
                "awarded": False,
                "reason": "already_awarded",
                "xp_granted": 0,
                "total_xp": int(status_row["total_xp"]),
                "level": int(status_row["level"]),
                "rank": str(status_row["rank"]),
            }

        status_row = conn.execute(
            "SELECT total_xp FROM hunter_status WHERE id = 1;"
        ).fetchone()
        current_total_xp = int(status_row["total_xp"]) if status_row is not None else 0

        new_total_xp = current_total_xp + xp_amount
        new_level, _, _ = calculate_level_from_total_xp(new_total_xp)
        new_rank = determine_rank_for_level(new_level)

        try:
            conn.execute(
                """
                INSERT INTO xp_transactions (quest_id, amount, created_at)
                VALUES (?, ?, ?);
                """,
                (quest_id, xp_amount, timestamp),
            )
        except sqlite3.IntegrityError:
            # Eşzamanlı/tekrarlı çağrıda UNIQUE kısıtı devreye girerse güvenli çık
            latest = conn.execute(
                "SELECT total_xp, level, rank FROM hunter_status WHERE id = 1;"
            ).fetchone()
            return {
                "awarded": False,
                "reason": "already_awarded",
                "xp_granted": 0,
                "total_xp": int(latest["total_xp"]),
                "level": int(latest["level"]),
                "rank": str(latest["rank"]),
            }

        conn.execute(
            """
            UPDATE daily_quests
            SET xp_awarded = 1
            WHERE id = ?;
            """,
            (quest_id,),
        )

        conn.execute(
            """
            INSERT INTO hunter_status (id, total_xp, level, rank)
            VALUES (1, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                total_xp = excluded.total_xp,
                level = excluded.level,
                rank = excluded.rank;
            """,
            (new_total_xp, new_level, new_rank),
        )

        return {
            "awarded": True,
            "reason": "granted",
            "xp_granted": xp_amount,
            "total_xp": new_total_xp,
            "level": new_level,
            "rank": new_rank,
        }