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
    "felsefe": "Felsefe",
    "literature": "Edebiyat",
    "edebiyat": "Edebiyat",
    "geometry": "Geometri",
    "geometri": "Geometri",
}


def format_tr_subject(raw_subject: str | None, exam_type: str | None = None) -> str:
    """
    Ders adını Türkçe ve sınav türü (TYT/AYT) ile birlikte döndürür.
    Örn: ('Biology', 'AYT') -> 'AYT-Biyoloji', ('Matematik', 'TYT') -> 'TYT-Matematik'
    """
    raw_s = (raw_subject or "").strip()
    exam_u = (exam_type or "").strip().upper()

    # Eğer zaten TYT-... veya AYT-... ile başlıyorsa normalize et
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
    Son 5 sınavdaki hata/boş sayılarına göre (durum_etiketi, renk_kodu, seri_ozeti) döner.
    Liste kronolojik (eski -> yeni) olmalıdır, en fazla 5 eleman.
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

    # 1. Stabil: Hiç hata/boş yoksa
    if total_5 == 0:
        return "Stabil", "#38BDF8", series_str

    # 2. Acil: Yüksek ve yoğun hata/boş (ör. 3-4-4-3-5)
    if (last_val >= 4 and second_half_avg >= 2.8) or (max_5 >= 4 and total_5 >= 14):
        return "Acil", "#EF4444", series_str

    # 3. Gerileyen: Son sınavda önceki orana göre artış varsa (ör. 0-0-0-1-2)
    if last_val > prev_val and second_half_avg >= first_half_avg:
        return "Gerileyen", "#F87171", series_str

    # 4. Toparlayan: Önceki/orta sınavlara göre son sınavda azalma varsa (ör. 0-1-2-1-0)
    if last_val < prev_val or (first_half_avg > last_val and second_half_avg <= max_5):
        return "Toparlayan", "#4ADE80", series_str

    # 5. Geliştirilmeli: Süregelen hata/boş (ör. 1-1-1-1-1)
    return "Geliştirilmeli", "#FBBF24", series_str


def get_topic_last5_exam_errors(
    topic_code: str,
    db_path: Path = DB_PATH,
) -> list[int]:
    """
    Konu için son 5 sınav/kayda ait hata+boş adetlerini (eski -> yeni, 5 elemanlı) döner.
    Kayıt yoksa [0, 0, 0, 0, 0] döner.
    """
    if not topic_code:
        return [0, 0, 0, 0, 0]

    buckets: list[int] = []
    with get_connection(db_path) as conn:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }

        if "review_items" in tables:
            cols = {
                r[1] for r in conn.execute("PRAGMA table_info(review_items);").fetchall()
            }
            topic_col = (
                "topic_code"
                if "topic_code" in cols
                else ("topic_id" if "topic_id" in cols else None)
            )
            ref_col = "session_ref_id" if "session_ref_id" in cols else None
            outcome_col = (
                "outcome_type"
                if "outcome_type" in cols
                else ("outcome" if "outcome" in cols else None)
            )
            date_col = "created_at" if "created_at" in cols else None

            if topic_col:
                out_cond = (
                    f"AND UPPER(COALESCE({outcome_col}, '')) IN ('YANLIS', 'WRONG', 'Y', 'BOS', 'BLANK', 'B')"
                    if outcome_col
                    else ""
                )
                if ref_col:
                    sql = f"""
                        SELECT COALESCE({ref_col}, rowid) AS grp_key, COUNT(*) AS cnt
                        FROM review_items
                        WHERE {topic_col} = ? {out_cond}
                        GROUP BY grp_key
                        ORDER BY grp_key ASC
                        LIMIT 5;
                    """
                else:
                    d_expr = f"SUBSTR(CAST({date_col} AS TEXT), 1, 10)" if date_col else "rowid"
                    sql = f"""
                        SELECT {d_expr} AS grp_key, COUNT(*) AS cnt
                        FROM review_items
                        WHERE {topic_col} = ? {out_cond}
                        GROUP BY grp_key
                        ORDER BY grp_key ASC
                        LIMIT 5;
                    """
                buckets = [int(r[1] or 0) for r in conn.execute(sql, (topic_code,)).fetchall()]

    vals = buckets[-5:]
    while len(vals) < 5:
        vals.insert(0, 0)
    return vals


def get_topic_last5_days_errors(
    topic_code: str,
    db_path: Path = DB_PATH,
) -> list[tuple[str, int]]:
    """
    Son 5 gün (bugün dahil geriye doğru 5 gün: D-4 .. bugün) için bu konuya ait
    hata + boş toplam sayılarını [(YYYY-MM-DD, adet), ...] olarak döndürür.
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

        if "review_items" in tables:
            cols = {
                r[1] for r in conn.execute("PRAGMA table_info(review_items);").fetchall()
            }
            topic_col = (
                "topic_code"
                if "topic_code" in cols
                else ("topic_id" if "topic_id" in cols else None)
            )
            outcome_col = (
                "outcome_type"
                if "outcome_type" in cols
                else ("outcome" if "outcome" in cols else None)
            )
            date_col = "created_at" if "created_at" in cols else None

            if topic_col and date_col:
                out_cond = (
                    f"AND UPPER(COALESCE({outcome_col}, '')) IN ('YANLIS', 'WRONG', 'Y', 'BOS', 'BLANK', 'B')"
                    if outcome_col
                    else ""
                )
                sql = f"""
                    SELECT SUBSTR(CAST({date_col} AS TEXT), 1, 10) AS d_key, COUNT(*) AS cnt
                    FROM review_items
                    WHERE {topic_col} = ?
                      AND SUBSTR(CAST({date_col} AS TEXT), 1, 10) BETWEEN ? AND ?
                      {out_cond}
                    GROUP BY d_key;
                """
                for r in conn.execute(sql, (topic_code, days[0], days[-1])).fetchall():
                    d_key = str(r[0])
                    if d_key in counts_by_day:
                        counts_by_day[d_key] = int(r[1] or 0)

    return [(d, counts_by_day[d]) for d in days]