from pathlib import Path

from config import DB_PATH
from db.database import get_connection


def get_hunter_status(db_path: Path = DB_PATH) -> dict:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, total_xp, level, rank
            FROM hunter_status
            WHERE id = 1;
            """
        ).fetchone()

    if row is None:
        return {"id": 1, "total_xp": 0, "level": 1, "rank": "E"}

    return dict(row)


def has_xp_transaction(quest_id: int, db_path: Path = DB_PATH) -> bool:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT 1
            FROM xp_transactions
            WHERE quest_id = ?;
            """,
            (quest_id,),
        ).fetchone()

    return row is not None


def list_xp_transactions(
    limit: int | None = None,
    db_path: Path = DB_PATH,
) -> list[dict]:
    query = """
        SELECT id, quest_id, amount, created_at
        FROM xp_transactions
        ORDER BY id DESC
    """
    params: list[object] = []

    if limit is not None:
        query += " LIMIT ?"
        params.append(limit)

    query += ";"

    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()

    return [dict(row) for row in rows]