# Dosya: engine/topic_history.py
from datetime import date, timedelta
from pathlib import Path

from config import DB_PATH
from db.database import get_connection

_SUBJECT_TR_MAP: dict[str, str] = {
    "math": "Matematik",
    "mathematics": "Matematik",
    "mathematic": "Matematik",
    "matematik": "Matematik",
    "ayt matematik": "Matematik",
    "ayt math": "Matematik",
    "physics": "Fizik",
    "fizik": "Fizik",
    "chemistry": "Kimya",
    "kimya": "Kimya",
    "biology": "Biyoloji",
    "biyoloji": "Biyoloji",
    "turkish": "Türkçe",
    "türkçe": "Türkçe",
    "turkce": "Türkçe",
    "geography": "Coğrafya",
    "coğrafya": "Coğrafya",
    "cografya": "Coğrafya",
    "history": "Tarih",
    "tarih": "Tarih",
    "philosophy": "Felsefe",
    "felsefe": "Philosophy",
    "literature": "Edebiyat",
    "edebiyat": "Edebiyat",
    "geometry": "Geometri",
    "geometri": "Geometri",
    "religion": "Din Kültürü",
}


def format_tr_subject(raw_subject: str | None, exam_type: str | None = None) -> str:
    """
    Ders adını Türkçe ve sınav türü (TYT/AYT) ile birlikte döndürür.
    """
    raw_s = (raw_subject or "").strip()
    exam_u = (exam_type or "").strip().upper()

    lower_full = raw_s.lower()
    if lower_full.startswith("tyt-") or lower_full.startswith("tyt "):
        exam_u = exam_u or "TYT"
        raw_s = raw_s[4:].strip(" -")
    elif lower_full.startswith("ayt-") or lower_full.startswith("ayt "):
        exam_u = exam_u or "AYT"
        raw_s = raw_s[4:].strip(" -")

    if "ayt" in lower_full and not exam_u:
        exam_u = "AYT"
    elif "tyt" in lower_full and not exam_u:
        exam_u = "TYT"

    key = raw_s.lower()
    tr_subj = _SUBJECT_TR_MAP.get(key)
    if not tr_subj:
        for k, v in _SUBJECT_TR_MAP.items():
            if k in key:
                tr_subj = v
                break
    if not tr_subj:
        tr_subj = raw_s or "Genel"

    if exam_u in ("TYT", "AYT"):
        return f"{exam_u}-{tr_subj}"
    return tr_subj


def classify_last5_pattern(last5_counts: list[int]) -> tuple[str, str, str]:
    """
    Son 5 sınavdaki hata+boş sayılarına göre (durum_etiketi, renk_kodu, seri_ozeti) döner.
    """
    vals = [max(0, int(v)) for v in (last5_counts or [])[-5:]]
    while len(vals) < 5:
        vals.insert(0, 0)

    series_str = "-".join(str(x) for x in vals)
    total_5 = sum(vals)
    max_5 = max(vals)
    last_val = vals[-1]
    prev_val = vals[-2]
    first_half_avg = sum(vals[:2]) / 2.0
    second_half_avg = sum(vals[2:]) / 3.0

    if total_5 == 0:
        return "Stabil", "#38BDF8", series_str

    if (last_val >= 4 and second_half_avg >= 2.8) or (max_5 >= 4 and total_5 >= 14):
        return "Acil", "#EF4444", series_str

    if last_val > prev_val and second_half_avg >= first_half_avg:
        return "Gerileyen", "#F87171", series_str

    if last_val < prev_val or (first_half_avg > last_val and second_half_avg <= max_5):
        return "Toparlayan", "#4ADE80", series_str

    return "Geliştirilmeli", "#FBBF24", series_str


def get_topic_last5_exam_errors(
    topic_code: str,
    db_path: Path = DB_PATH,
) -> list[int]:
    """
    `exam_mistakes` tablosundan ilgili `topic_id` için son 5 denemedeki
    (wrong_count + blank_count) toplamlarını kronolojik (5 elemanlı) döner.
    """
    if not topic_code:
        return [0, 0, 0, 0, 0]

    with get_connection(db_path) as conn:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }
        if "exam_mistakes" not in tables:
            return [0, 0, 0, 0, 0]

        cols = {
            r[1] for r in conn.execute("PRAGMA table_info(exam_mistakes);").fetchall()
        }
        w_expr = "COALESCE(wrong_count, 0)" if "wrong_count" in cols else "0"
        b_expr = "COALESCE(blank_count, 0)" if "blank_count" in cols else "0"
        exam_col = "exam_id" if "exam_id" in cols else "id"

        rows = conn.execute(
            f"""
            SELECT {exam_col}, SUM({w_expr} + {b_expr}) AS err_cnt
            FROM exam_mistakes
            WHERE topic_id = ?
            GROUP BY {exam_col}
            ORDER BY {exam_col} ASC;
            """,
            (topic_code,),
        ).fetchall()

    vals = [max(0, int(r[1] or 0)) for r in rows][-5:]
    while len(vals) < 5:
        vals.insert(0, 0)
    return vals


def get_topic_last5_days_errors(
    topic_code: str,
    db_path: Path = DB_PATH,
) -> list[tuple[str, int]]:
    """
    Son 5 gün (bugün dahil geriye doğru 5 gün) için `exam_mistakes` + `exams.exam_date`
    üzerinden (wrong_count + blank_count) toplamlarını [(tarih, adet), ...] döner.
    """
    today = date.today()
    days = [(today - timedelta(days=offset)).isoformat() for offset in range(4, -1, -1)]
    counts_by_day: dict[str, int] = {d: 0 for d in days}

    if not topic_code:
        return [(d, 0) for d in days]

    with get_connection(db_path) as conn:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }
        if "exam_mistakes" not in tables or "exams" not in tables:
            return [(d, 0) for d in days]

        m_cols = {
            r[1] for r in conn.execute("PRAGMA table_info(exam_mistakes);").fetchall()
        }
        e_cols = {
            r[1] for r in conn.execute("PRAGMA table_info(exams);").fetchall()
        }
        if "exam_id" not in m_cols or "exam_date" not in e_cols:
            return [(d, 0) for d in days]

        w_expr = "COALESCE(em.wrong_count, 0)" if "wrong_count" in m_cols else "0"
        b_expr = "COALESCE(em.blank_count, 0)" if "blank_count" in m_cols else "0"

        rows = conn.execute(
            f"""
            SELECT SUBSTR(CAST(e.exam_date AS TEXT), 1, 10) AS d_key,
                   SUM({w_expr} + {b_expr}) AS err_cnt
            FROM exam_mistakes em
            JOIN exams e ON e.id = em.exam_id
            WHERE em.topic_id = ?
              AND SUBSTR(CAST(e.exam_date AS TEXT), 1, 10) BETWEEN ? AND ?
            GROUP BY d_key;
            """,
            (topic_code, days[0], days[-1]),
        ).fetchall()

        for r in rows:
            d_key = str(r[0] or "")
            if d_key in counts_by_day:
                counts_by_day[d_key] = max(0, int(r[1] or 0))

    return [(d, counts_by_day[d]) for d in days]