# Dosya: engine/yks_score_calculator.py
from pathlib import Path
from config import DB_PATH
from db.database import get_connection


def _safe_get_obp(db_path: Path) -> tuple[float, bool]:
    """user_settings tablosundan OBP ve kırık OBP bilgisini güvenli şekilde okur."""
    try:
        with get_connection(db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    obp REAL NOT NULL DEFAULT 0.0,
                    obp_broken INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO user_settings (id, obp, obp_broken)
                VALUES (1, 0.0, 0)
                """
            )
            row = conn.execute(
                "SELECT obp, obp_broken FROM user_settings WHERE id = 1"
            ).fetchone()
            conn.commit()
        if not row:
            return 0.0, False
        return float(row[0] or 0.0), bool(row[1])
    except Exception:
        return 0.0, False


def calculate_obp_contribution(obp: float, obp_broken: bool = False) -> float:
    """0-100 aralığındaki OBP'nin yerleştirme puanına katkısını (x0.6 veya x0.3) döner."""
    safe_obp = max(0.0, min(100.0, float(obp or 0.0)))
    factor = 0.3 if obp_broken else 0.6
    return round(safe_obp * factor, 3)


def calculate_tyt_score_from_row(row, obp: float, obp_broken: bool = False) -> float:
    """exams satırından OBP dahil yaklaşık TYT puanı üretir."""
    obp_bonus = calculate_obp_contribution(obp, obp_broken)

    t_net = float(row["net_turkce"] or 0.0)
    s_net = float(row["net_sosyal"] or 0.0)
    m_net = float(row["net_matematik"] or 0.0)
    f_net = float(row["net_fen"] or 0.0)
    tot_net = float(row["total_net"] or 0.0)

    has_breakdown = any(
        row[k] is not None
        for k in ("net_turkce", "net_sosyal", "net_matematik", "net_fen")
    )

    if has_breakdown:
        raw_tyt = 100.0 + (t_net * 3.33) + (s_net * 3.33) + (m_net * 3.33) + (f_net * 3.33)
    else:
        raw_tyt = 100.0 + (tot_net * 3.33)

    return round(max(0.0, min(560.0, raw_tyt + obp_bonus)), 2)


def calculate_ayt_placement_score(
    ayt_row,
    latest_tyt_net: float,
    obp: float,
    obp_broken: bool = False,
) -> float:
    """AYT denemesi + en güncel TYT neti + OBP katkısıyla yaklaşık yerleştirme puanı üretir."""
    obp_bonus = calculate_obp_contribution(obp, obp_broken)
    ayt_net = float(ayt_row["total_net"] or 0.0)

    tyt_component = 100.0 + (float(latest_tyt_net or 0.0) * 1.33)
    ayt_component = ayt_net * 3.0
    total = tyt_component + ayt_component + obp_bonus
    return round(max(0.0, min(600.0, total)), 2)


def get_avg_yks_scores_for_exam_type(
    exam_type: str,
    db_path: Path = DB_PATH,
) -> tuple[float, float]:
    """Son 5 ve son 10 deneme için OBP dahil ortalama puanı (avg5_score, avg10_score) döner."""
    if exam_type not in ("TYT", "AYT"):
        raise ValueError(f"Geçersiz sınav türü: {exam_type}")

    obp, obp_broken = _safe_get_obp(db_path)

    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, exam_type, exam_date, net_turkce, net_sosyal,
                   net_matematik, net_fen, net_ayt_mat, net_ayt_fen, total_net
            FROM exams
            WHERE exam_type = ?
            ORDER BY exam_date DESC, id DESC
            LIMIT 10;
            """,
            (exam_type,),
        ).fetchall()

        latest_tyt_row = conn.execute(
            """
            SELECT total_net
            FROM exams
            WHERE exam_type = 'TYT'
            ORDER BY exam_date DESC, id DESC
            LIMIT 1;
            """
        ).fetchone()

    if not rows:
        return 0.0, 0.0

    latest_tyt_net = (
        float(latest_tyt_row["total_net"])
        if latest_tyt_row and latest_tyt_row["total_net"] is not None
        else 0.0
    )

    scores: list[float] = []
    for r in rows:
        if exam_type == "TYT":
            scores.append(calculate_tyt_score_from_row(r, obp=obp, obp_broken=obp_broken))
        else:
            scores.append(
                calculate_ayt_placement_score(
                    r, latest_tyt_net=latest_tyt_net, obp=obp, obp_broken=obp_broken
                )
            )

    last_5 = scores[:5]
    avg5_score = round(sum(last_5) / len(last_5), 2)
    avg10_score = round(sum(scores) / len(scores), 2)
    return avg5_score, avg10_score
# Dosya: engine/yks_score_calculator.py (sonuna eklenecek fonksiyonlar)
def save_user_obp(
    obp: float, obp_broken: bool = False, db_path: Path = DB_PATH
) -> tuple[float, bool]:
  """Kullanıcının OBP (0-100) ve kırık OBP bilgisini user_settings tablosuna kaydeder."""
  clean_obp = round(max(0.0, min(100.0, float(obp or 0.0))), 2)
  broken_flag = bool(obp_broken)
  with get_connection(db_path) as conn:
    conn.execute("""
            CREATE TABLE IF NOT EXISTS user_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                obp REAL NOT NULL DEFAULT 0.0,
                obp_broken INTEGER NOT NULL DEFAULT 0
            )
            """)
    conn.execute(
        """
            INSERT INTO user_settings (id, obp, obp_broken)
            VALUES (1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                obp = excluded.obp,
                obp_broken = excluded.obp_broken
            """,
        (clean_obp, 1 if broken_flag else 0),
    )
    conn.commit()
  return clean_obp, broken_flag


def get_user_obp_settings(db_path: Path = DB_PATH) -> tuple[float, bool]:
  return _safe_get_obp(db_path)


def get_combined_yks_placement_scores(db_path: Path = DB_PATH) -> dict:
  """
    TYT + AYT + OBP formülüyle birleşik YKS Yerleştirme Puanı (Avg5 ve Avg10) hesaplar:
      - TYT katkısı (%40): 100 + (TYT_Net * 1.33)
      - AYT katkısı (%60): AYT_Net * 3.0
      - OBP katkısı: OBP * 0.6 (kırık OBP ise OBP * 0.3)
    AYT denemesi girilmemişse bile TYT + OBP üzerinden güncel tahmini puanı üretir.
    """
  obp, obp_broken = _safe_get_obp(db_path)
  obp_bonus = calculate_obp_contribution(obp, obp_broken)

  with get_connection(db_path) as conn:
    tyt_rows = conn.execute("""
            SELECT total_net FROM exams
            WHERE exam_type = 'TYT'
            ORDER BY exam_date DESC, id DESC
            LIMIT 10;
            """).fetchall()
    ayt_rows = conn.execute("""
            SELECT total_net FROM exams
            WHERE exam_type = 'AYT'
            ORDER BY exam_date DESC, id DESC
            LIMIT 10;
            """).fetchall()

  tyt_nets = [float(r[0] or 0.0) for r in tyt_rows]
  ayt_nets = [float(r[0] or 0.0) for r in ayt_rows]

  tyt_avg5_net = sum(tyt_nets[:5]) / len(tyt_nets[:5]) if tyt_nets else 0.0
  tyt_avg10_net = sum(tyt_nets) / len(tyt_nets) if tyt_nets else 0.0

  ayt_avg5_net = sum(ayt_nets[:5]) / len(ayt_nets[:5]) if ayt_nets else 0.0
  ayt_avg10_net = sum(ayt_nets) / len(ayt_nets) if ayt_nets else 0.0

  has_any_exam = bool(tyt_nets or ayt_nets)
  base_const = 100.0 if has_any_exam else 0.0

  yks_avg5 = round(
      min(
          600.0,
          base_const + (tyt_avg5_net * 1.33) + (ayt_avg5_net * 3.0) + obp_bonus,
      ),
      2,
  )
  yks_avg10 = round(
      min(
          600.0,
          base_const
          + (tyt_avg10_net * 1.33)
          + (ayt_avg10_net * 3.0)
          + obp_bonus,
      ),
      2,
  )

  return {
      "obp": obp,
      "obp_broken": obp_broken,
      "obp_bonus": round(obp_bonus, 2),
      "tyt_avg5_net": round(tyt_avg5_net, 2),
      "ayt_avg5_net": round(ayt_avg5_net, 2),
      "yks_avg5": yks_avg5,
      "yks_avg10": yks_avg10,
  }