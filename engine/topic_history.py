# Dosya: engine/topic_history.py
from datetime import date, timedelta
from pathlib import Path
import sqlite3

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
    "chemisrty": "Kimya",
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
    "religion": "Din Kültürü",
    "din kültürü": "Din Kültürü",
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
    Son 5 oturumdaki (deneme + branş/test) hata+boş sayılarına göre
    (durum_etiketi, renk_kodu, seri_ozeti) döner.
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


def _resolve_topic_aliases(conn, topic_key: str) -> set[str]:
    """Verilen topic_id veya topic_code için eşleşebilecek tüm konu anahtarlarını döner."""
    key = str(topic_key or "").strip()
    if not key:
        return set()

    aliases: set[str] = {key, key.lower()}
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(topics);").fetchall()}
        has_code = "topic_code" in cols
        if has_code:
            rows = conn.execute(
                "SELECT id, topic_code FROM topics WHERE id = ? OR topic_code = ?;",
                (key, key),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, NULL AS topic_code FROM topics WHERE id = ?;",
                (key,),
            ).fetchall()

        for r in rows:
            if r["id"] is not None:
                val = str(r["id"]).strip()
                aliases.add(val)
                aliases.add(val.lower())
            if "topic_code" in r.keys() and r["topic_code"] is not None:
                cval = str(r["topic_code"]).strip()
                aliases.add(cval)
                aliases.add(cval.lower())
    except sqlite3.Error:
        pass

    return {a for a in aliases if a}


def get_topic_last5_exam_errors(
    topic_code: str,
    db_path: Path = DB_PATH,
) -> list[int]:
    """
    Hem `exam_mistakes` (Deneme) hem de `practice_mistakes` (Branş / Test)
    kayıtlarından ilgili konu için son 5 oturumdaki (wrong + blank) adetlerini
    kronolojik (5 elemanlı) döner.
    """
    if not topic_code:
        return [0, 0, 0, 0, 0]

    # (sort_date, order_key, error_count)
    events: list[tuple[str, int, int]] = []

    with get_connection(db_path) as conn:
        aliases = _resolve_topic_aliases(conn, topic_code)
        if not aliases:
            aliases = {str(topic_code).strip(), str(topic_code).strip().lower()}

        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }

        # 1) Deneme kayıtları
        if "exam_mistakes" in tables:
            cols = {
                r[1]
                for r in conn.execute("PRAGMA table_info(exam_mistakes);").fetchall()
            }
            w_expr = "COALESCE(em.wrong_count, 0)" if "wrong_count" in cols else "0"
            b_expr = "COALESCE(em.blank_count, 0)" if "blank_count" in cols else "0"
            exam_col = "em.exam_id" if "exam_id" in cols else "em.id"

            if "exams" in tables and "exam_id" in cols:
                rows = conn.execute(
                    f"""
                    SELECT
                        {exam_col} AS ref_id,
                        COALESCE(e.exam_date, '') AS sort_dt,
                        em.topic_id,
                        SUM({w_expr} + {b_expr}) AS err_cnt
                    FROM exam_mistakes em
                    LEFT JOIN exams e ON e.id = em.exam_id
                    GROUP BY em.topic_id, {exam_col};
                    """
                ).fetchall()
            else:
                rows = conn.execute(
                    f"""
                    SELECT
                        {exam_col} AS ref_id,
                        '' AS sort_dt,
                        em.topic_id,
                        SUM({w_expr} + {b_expr}) AS err_cnt
                    FROM exam_mistakes em
                    GROUP BY em.topic_id, {exam_col};
                    """
                ).fetchall()

            for r in rows:
                tid = str(r["topic_id"] or "").strip()
                if tid not in aliases and tid.lower() not in aliases:
                    continue
                cnt = max(0, int(r["err_cnt"] or 0))
                if cnt > 0:
                    events.append(
                        (str(r["sort_dt"] or ""), int(r["ref_id"] or 0), cnt)
                    )

        # 2) Branş ve Test kayıtları (practice_mistakes)
        if "practice_mistakes" in tables:
            pm_cols = {
                r[1]
                for r in conn.execute(
                    "PRAGMA table_info(practice_mistakes);"
                ).fetchall()
            }
            if "topic_id" in pm_cols and "outcome_type" in pm_cols:
                sess_expr = (
                    "COALESCE(pm.session_id, pm.id)"
                    if "session_id" in pm_cols
                    else "pm.id"
                )
                if "practice_sessions" in tables and "session_id" in pm_cols:
                    ps_cols = {
                        r[1]
                        for r in conn.execute(
                            "PRAGMA table_info(practice_sessions);"
                        ).fetchall()
                    }
                    date_col = (
                        "session_date"
                        if "session_date" in ps_cols
                        else ("created_at" if "created_at" in ps_cols else "id")
                    )
                    pm_rows = conn.execute(
                        f"""
                        SELECT
                            {sess_expr} AS ref_id,
                            COALESCE(ps.{date_col}, '') AS sort_dt,
                            pm.topic_id,
                            SUM(
                                CASE
                                    WHEN UPPER(TRIM(COALESCE(pm.outcome_type, ''))) IN ('YANLIS', 'BOS')
                                    THEN 1 ELSE 0
                                END
                            ) AS err_cnt
                        FROM practice_mistakes pm
                        LEFT JOIN practice_sessions ps ON ps.id = pm.session_id
                        GROUP BY pm.topic_id, {sess_expr};
                        """
                    ).fetchall()
                else:
                    pm_rows = conn.execute(
                        f"""
                        SELECT
                            {sess_expr} AS ref_id,
                            '' AS sort_dt,
                            pm.topic_id,
                            SUM(
                                CASE
                                    WHEN UPPER(TRIM(COALESCE(pm.outcome_type, ''))) IN ('YANLIS', 'BOS')
                                    THEN 1 ELSE 0
                                END
                            ) AS err_cnt
                        FROM practice_mistakes pm
                        GROUP BY pm.topic_id, {sess_expr};
                        """
                    ).fetchall()

                for r in pm_rows:
                    tid = str(r["topic_id"] or "").strip()
                    if tid not in aliases and tid.lower() not in aliases:
                        continue
                    cnt = max(0, int(r["err_cnt"] or 0))
                    if cnt > 0:
                        events.append(
                            (str(r["sort_dt"] or ""), int(r["ref_id"] or 0), cnt)
                        )

    events.sort(key=lambda item: (item[0], item[1]))
    vals = [ev[2] for ev in events][-5:]
    while len(vals) < 5:
        vals.insert(0, 0)
    return vals


def get_topic_last5_days_errors(
    topic_code: str,
    db_path: Path = DB_PATH,
) -> list[tuple[str, int]]:
    """
    Son 5 gün (bugün dahil geriye doğru 5 gün) için hem `exam_mistakes` + `exams`
    hem de `practice_mistakes` + `practice_sessions` üzerinden (yanlış + boş)
    toplamlarını [(tarih, adet), ...] döner.
    """
    today = date.today()
    days = [
        (today - timedelta(days=offset)).isoformat() for offset in range(4, -1, -1)
    ]
    counts_by_day: dict[str, int] = {d: 0 for d in days}

    if not topic_code:
        return [(d, 0) for d in days]

    with get_connection(db_path) as conn:
        aliases = _resolve_topic_aliases(conn, topic_code)
        if not aliases:
            aliases = {str(topic_code).strip(), str(topic_code).strip().lower()}

        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }

        # 1) Deneme hataları
        if "exam_mistakes" in tables and "exams" in tables:
            m_cols = {
                r[1]
                for r in conn.execute("PRAGMA table_info(exam_mistakes);").fetchall()
            }
            e_cols = {
                r[1] for r in conn.execute("PRAGMA table_info(exams);").fetchall()
            }
            if "exam_id" in m_cols and "exam_date" in e_cols:
                w_expr = (
                    "COALESCE(em.wrong_count, 0)" if "wrong_count" in m_cols else "0"
                )
                b_expr = (
                    "COALESCE(em.blank_count, 0)" if "blank_count" in m_cols else "0"
                )

                rows = conn.execute(
                    f"""
                    SELECT
                        SUBSTR(CAST(e.exam_date AS TEXT), 1, 10) AS d_key,
                        em.topic_id,
                        SUM({w_expr} + {b_expr}) AS err_cnt
                    FROM exam_mistakes em
                    JOIN exams e ON e.id = em.exam_id
                    WHERE SUBSTR(CAST(e.exam_date AS TEXT), 1, 10) BETWEEN ? AND ?
                    GROUP BY d_key, em.topic_id;
                    """,
                    (days[0], days[-1]),
                ).fetchall()

                for r in rows:
                    tid = str(r["topic_id"] or "").strip()
                    d_key = str(r["d_key"] or "")
                    if d_key in counts_by_day and (
                        tid in aliases or tid.lower() in aliases
                    ):
                        counts_by_day[d_key] += max(0, int(r["err_cnt"] or 0))

        # 2) Branş / Test hataları
        if "practice_mistakes" in tables and "practice_sessions" in tables:
            pm_cols = {
                r[1]
                for r in conn.execute(
                    "PRAGMA table_info(practice_mistakes);"
                ).fetchall()
            }
            ps_cols = {
                r[1]
                for r in conn.execute(
                    "PRAGMA table_info(practice_sessions);"
                ).fetchall()
            }
            date_col = (
                "session_date"
                if "session_date" in ps_cols
                else ("created_at" if "created_at" in ps_cols else None)
            )
            if date_col and "session_id" in pm_cols and "topic_id" in pm_cols:
                pm_rows = conn.execute(
                    f"""
                    SELECT
                        SUBSTR(CAST(ps.{date_col} AS TEXT), 1, 10) AS d_key,
                        pm.topic_id,
                        SUM(
                            CASE
                                WHEN UPPER(TRIM(COALESCE(pm.outcome_type, ''))) IN ('YANLIS', 'BOS')
                                THEN 1 ELSE 0
                            END
                        ) AS err_cnt
                    FROM practice_mistakes pm
                    JOIN practice_sessions ps ON ps.id = pm.session_id
                    WHERE SUBSTR(CAST(ps.{date_col} AS TEXT), 1, 10) BETWEEN ? AND ?
                    GROUP BY d_key, pm.topic_id;
                    """,
                    (days[0], days[-1]),
                ).fetchall()

                for r in pm_rows:
                    tid = str(r["topic_id"] or "").strip()
                    d_key = str(r["d_key"] or "")
                    if d_key in counts_by_day and (
                        tid in aliases or tid.lower() in aliases
                    ):
                        counts_by_day[d_key] += max(0, int(r["err_cnt"] or 0))

    return [(d, counts_by_day[d]) for d in days]