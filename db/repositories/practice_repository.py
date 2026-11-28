# Dosya: db/repositories/practice_repository.py
from pathlib import Path
from db.database import get_connection
from engine.review_flow import calculate_session_stats

SUBJECT_ALIASES: dict[str, tuple[str, ...]] = {
    "türkçe": ("türkçe", "turkce", "turkish"),
    "sosyal": ("sosyal", "social", "tarih", "coğrafya", "felsefe", "din"),
    "matematik": ("matematik", "math", "mathematics", "ayt matematik"),
    "fen": (
        "fen",
        "science",
        "fizik",
        "kimya",
        "biyoloji",
        "physics",
        "chemistry",
        "biology",
    ),
    "ayt matematik": ("ayt matematik", "matematik", "mathematics"),
    "fizik": ("fizik", "physics", "fen"),
    "kimya": ("kimya", "chemistry", "fen"),
    "biyoloji": ("biyoloji", "biology", "fen"),
    "edebiyat": ("edebiyat", "türk dili ve edebiyatı", "turkish"),
    "tarih": ("tarih", "history", "sosyal"),
    "coğrafya": ("coğrafya", "cografya", "geography", "sosyal"),
}

def get_topics_by_subject(
    subject: str,
    query_text: str = "",
    db_path: Path | None = None,
    exam_type: str | None = None,
) -> list[tuple[str, str, str]]:
  """
    Veritabanındaki topics tablosundan ilgili derse ve (varsa) exam_type'a ('TYT' / 'AYT')
    göre konuları döner: [(id, exam_type, label), ...]
    """
  subj_key = (subject or "").strip().lower()
  aliases = SUBJECT_ALIASES.get(subj_key, (subj_key,))
  subj_placeholders = ", ".join("LOWER(?)" for _ in aliases)

  params: list[object] = list(aliases)
  where_clauses = [f"LOWER(subject) IN ({subj_placeholders})"]

  if exam_type in ("TYT", "AYT"):
    where_clauses.append("UPPER(exam_type) = ?")
    params.append(exam_type)

  sql = f"""
        SELECT id, exam_type, subject, topic_name
        FROM topics
        WHERE {" AND ".join(where_clauses)}
        ORDER BY exam_type, topic_name
    """
  with get_connection(db_path) as conn:
    rows = conn.execute(sql, params).fetchall()

  q = (query_text or "").strip().lower()
  results: list[tuple[str, str, str]] = []
  for topic_id, db_exam_type, db_subject, topic_name in rows:
    label = f"[{db_exam_type} - {db_subject}] {topic_name} ({topic_id})"
    if not q or q in label.lower():
      results.append((str(topic_id), str(db_exam_type), label))
  return results

def save_practice_session(
    session_type: str,  # "BRANS" veya "TEST"
    subject: str,
    title: str,
    session_date: str,
    correct: int,
    wrong: int,
    blank: int,
    db_path: Path | None = None,
) -> int:
  net, accuracy = calculate_session_stats(correct, wrong, blank)
  with get_connection(db_path) as conn:
    cur = conn.execute(
        """
            INSERT INTO practice_sessions (
                session_type, subject, title, session_date,
                correct_count, wrong_count, blank_count, net_score, accuracy_rate
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
        (
            session_type,
            subject,
            title.strip() or f"{subject} {session_type}",
            session_date,
            correct,
            wrong,
            blank,
            net,
            accuracy,
        ),
    )
    return int(cur.lastrowid)


def save_practice_mistake(
    session_id: int,
    topic_id: str,
    outcome_type: str,  # "YANLIS" veya "BOS"
    item_order: int,
    reason: str,
    db_path: Path | None = None,
) -> None:
  with get_connection(db_path) as conn:
    conn.execute(
        """
            INSERT INTO practice_mistakes (
                session_id, topic_id, outcome_type, item_order, reason
            ) VALUES (?, ?, ?, ?, ?)
            """,
        (session_id, topic_id, outcome_type, item_order, reason),
    )


def save_review_item(
    db_path: Path | None,
    session_ref_type: str,
    session_ref_id: int,
    subject: str,
    outcome_type: str,
    item_order: int,
    topic_code: str,
    error_reason: str,
) -> None:
  """ExamView çağrıları için practice_mistakes / exam_mistakes köprüsü."""
  if session_ref_type == "PRACTICE":
    save_practice_mistake(
        session_id=session_ref_id,
        topic_id=topic_code,
        outcome_type=outcome_type,
        item_order=item_order,
        reason=error_reason,
        db_path=db_path,
    )
  else:
    # TYT / AYT denemeleri için mevcut exam_mistakes + mistake_reasons tablolarına yaz
    wrong_inc = 1 if outcome_type == "YANLIS" else 0
    blank_inc = 1 if outcome_type == "BOS" else 0
    with get_connection(db_path) as conn:
      conn.execute(
          """
                INSERT INTO exam_mistakes (exam_id, topic_id, wrong_count, blank_count, suspect_correct_count)
                VALUES (?, ?, ?, ?, 0)
                ON CONFLICT(exam_id, topic_id) DO UPDATE SET
                    wrong_count = wrong_count + excluded.wrong_count,
                    blank_count = blank_count + excluded.blank_count
                """,
          (session_ref_id, topic_code, wrong_inc, blank_inc),
      )
      row = conn.execute(
          "SELECT id FROM exam_mistakes WHERE exam_id = ? AND topic_id = ?",
          (session_ref_id, topic_code),
      ).fetchone()
      if row:
        conn.execute(
            """
                    INSERT OR IGNORE INTO mistake_reasons (exam_mistake_id, reason)
                    VALUES (?, ?)
                    """,
            (int(row[0]), error_reason),
        )


def get_practice_progress(
    subject: str | None = None, db_path: Path | None = None
):
  sql = """
        SELECT id, session_type, subject, title, session_date,
               correct_count, wrong_count, blank_count, net_score, accuracy_rate
        FROM practice_sessions
    """
  params: list[object] = []
  if subject:
    sql += " WHERE LOWER(subject) = LOWER(?)"
    params.append(subject)
  sql += " ORDER BY session_date ASC, id ASC"

  with get_connection(db_path) as conn:
    rows = conn.execute(sql, params).fetchall()

  total_q = sum((r[5] + r[6] + r[7]) for r in rows)
  total_c = sum(r[5] for r in rows)
  avg_acc = round((total_c / total_q) * 100.0, 2) if total_q > 0 else 0.0
  return {
      "rows": rows,
      "session_count": len(rows),
      "total_questions": total_q,
      "avg_accuracy": avg_acc,
  }


def get_subject_progress(
    subject: str | None = None, db_path: Path | None = None
):
  return get_practice_progress(subject=subject, db_path=db_path)