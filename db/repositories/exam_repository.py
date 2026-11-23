from pathlib import Path
from typing import Iterable

from config import DB_PATH, REASON_MULTIPLIERS
from db.database import get_connection
from engine.net_calculator import calculate_ayt_nets, calculate_tyt_nets


def create_tyt_exam(
    title: str,
    exam_date: str,
    answers_by_subject: dict[str, tuple[int, int]],
    notes: str | None = None,
    db_path: Path = DB_PATH,
) -> int:
    """TYT netlerini hesaplayıp denemeyi kaydeder ve yeni exam_id döndürür."""
    nets = calculate_tyt_nets(answers_by_subject)

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO exams (
                title, exam_type, exam_date,
                net_turkce, net_sosyal, net_matematik, net_fen,
                net_ayt_mat, net_ayt_fen,
                total_net, notes
            )
            VALUES (?, 'TYT', ?, ?, ?, ?, ?, NULL, NULL, ?, ?);
            """,
            (
                title,
                exam_date,
                nets["net_turkce"],
                nets["net_sosyal"],
                nets["net_matematik"],
                nets["net_fen"],
                nets["total_net"],
                notes,
            ),
        )
        return int(cursor.lastrowid)


def create_ayt_exam(
    title: str,
    exam_date: str,
    answers_by_subject: dict[str, tuple[int, int]],
    notes: str | None = None,
    db_path: Path = DB_PATH,
) -> int:
    """AYT netlerini hesaplayıp denemeyi kaydeder ve yeni exam_id döndürür."""
    nets = calculate_ayt_nets(answers_by_subject)

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO exams (
                title, exam_type, exam_date,
                net_turkce, net_sosyal, net_matematik, net_fen,
                net_ayt_mat, net_ayt_fen,
                total_net, notes
            )
            VALUES (?, 'AYT', ?, NULL, NULL, NULL, NULL, ?, ?, ?, ?);
            """,
            (
                title,
                exam_date,
                nets["net_ayt_mat"],
                nets["net_ayt_fen"],
                nets["total_net"],
                notes,
            ),
        )
        return int(cursor.lastrowid)


def get_exam_by_id(exam_id: int, db_path: Path = DB_PATH) -> dict | None:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM exams WHERE id = ?;", (exam_id,)).fetchone()
    return dict(row) if row is not None else None


def list_exams(
    exam_type: str | None = None,
    limit: int | None = None,
    db_path: Path = DB_PATH,
) -> list[dict]:
    query = "SELECT * FROM exams"
    params: list[object] = []

    if exam_type is not None:
        query += " WHERE exam_type = ?"
        params.append(exam_type)

    query += " ORDER BY exam_date DESC, id DESC"

    if limit is not None:
        query += " LIMIT ?"
        params.append(limit)

    query += ";"

    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def delete_exam(exam_id: int, db_path: Path = DB_PATH) -> bool:
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM exams WHERE id = ?;", (exam_id,))
        return cursor.rowcount > 0


def upsert_exam_mistake(
    exam_id: int,
    topic_id: str,
    wrong_count: int = 0,
    blank_count: int = 0,
    suspect_correct_count: int = 0,
    reasons: Iterable[str] = (),
    db_path: Path = DB_PATH,
) -> int:
    """
    Bir denemedeki konu hata kaydını ekler/günceller ve ilişkili hata nedenlerini
    senkronize eder.
    """
    if wrong_count < 0 or blank_count < 0 or suspect_correct_count < 0:
        raise ValueError("Hata, boş ve şüpheli doğru sayıları negatif olamaz.")

    unique_reasons = list(dict.fromkeys(reasons))
    for reason in unique_reasons:
        if reason not in REASON_MULTIPLIERS:
            raise ValueError(f"Geçersiz hata nedeni: {reason}")

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO exam_mistakes (
                exam_id, topic_id, wrong_count, blank_count, suspect_correct_count
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(exam_id, topic_id) DO UPDATE SET
                wrong_count = excluded.wrong_count,
                blank_count = excluded.blank_count,
                suspect_correct_count = excluded.suspect_correct_count;
            """,
            (exam_id, topic_id, wrong_count, blank_count, suspect_correct_count),
        )

        mistake_row = conn.execute(
            """
            SELECT id FROM exam_mistakes
            WHERE exam_id = ? AND topic_id = ?;
            """,
            (exam_id, topic_id),
        ).fetchone()
        mistake_id = int(mistake_row["id"])

        # Mevcut nedenleri temizleyip seçili nedenleri yaz
        conn.execute(
            "DELETE FROM mistake_reasons WHERE exam_mistake_id = ?;",
            (mistake_id,),
        )
        for reason in unique_reasons:
            conn.execute(
                """
                INSERT INTO mistake_reasons (exam_mistake_id, reason)
                VALUES (?, ?);
                """,
                (mistake_id, reason),
            )

        return mistake_id


def get_mistakes_for_exam(exam_id: int, db_path: Path = DB_PATH) -> list[dict]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                em.id,
                em.exam_id,
                em.topic_id,
                t.subject,
                t.topic_name,
                em.wrong_count,
                em.blank_count,
                em.suspect_correct_count,
                GROUP_CONCAT(mr.reason, ',') AS reasons_csv
            FROM exam_mistakes em
            JOIN topics t ON t.id = em.topic_id
            LEFT JOIN mistake_reasons mr ON mr.exam_mistake_id = em.id
            WHERE em.exam_id = ?
            GROUP BY em.id
            ORDER BY t.subject ASC, t.topic_name ASC;
            """,
            (exam_id,),
        ).fetchall()

    results: list[dict] = []
    for row in rows:
        item = dict(row)
        csv_val = item.pop("reasons_csv")
        item["reasons"] = csv_val.split(",") if csv_val else []
        results.append(item)
    return results