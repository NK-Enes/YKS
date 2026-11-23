from datetime import datetime, timezone
from pathlib import Path

from config import DB_PATH
from db.database import get_connection


def create_target(
    exam_type: str,
    program_name: str,
    target_net: float,
    target_rank: int | None = None,
    source: str = "local",
    updated_at: str | None = None,
    db_path: Path = DB_PATH,
) -> int:
    if exam_type not in ("TYT", "AYT"):
        raise ValueError(f"Geçersiz sınav türü: {exam_type}")
    if not program_name.strip():
        raise ValueError("Hedef program adı boş olamaz.")
    if target_net < 0:
        raise ValueError("Hedef net negatif olamaz.")
    if target_rank is not None and target_rank <= 0:
        raise ValueError("Hedef sıralama pozitif olmalıdır.")

    timestamp = updated_at or datetime.now(timezone.utc).isoformat()

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO targets (
                exam_type,
                program_name,
                target_rank,
                target_net,
                source,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (
                exam_type,
                program_name.strip(),
                target_rank,
                float(target_net),
                source,
                timestamp,
            ),
        )
        return int(cursor.lastrowid)


def list_targets(
    exam_type: str | None = None,
    db_path: Path = DB_PATH,
) -> list[dict]:
    query = """
        SELECT
            id,
            exam_type,
            program_name,
            target_rank,
            target_net,
            source,
            updated_at
        FROM targets
    """
    params: list[object] = []

    if exam_type is not None:
        query += " WHERE exam_type = ?"
        params.append(exam_type)

    query += " ORDER BY target_net ASC, id ASC;"

    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()

    return [dict(row) for row in rows]


def delete_target(target_id: int, db_path: Path = DB_PATH) -> bool:
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM targets WHERE id = ?;", (target_id,))
        return cursor.rowcount > 0