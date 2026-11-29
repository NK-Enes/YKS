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