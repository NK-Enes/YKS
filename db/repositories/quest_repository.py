from pathlib import Path

from config import DB_PATH
from db.database import get_connection


def get_quests_by_date(quest_date: str, db_path: Path = DB_PATH) -> list[dict]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                dq.id,
                dq.quest_date,
                dq.title,
                dq.related_topic_id,
                t.subject,
                t.topic_name,
                dq.target_count,
                dq.current_count,
                dq.unit,
                dq.xp_reward,
                dq.is_completed,
                dq.is_carryover,
                dq.xp_awarded
            FROM daily_quests dq
            LEFT JOIN topics t ON t.id = dq.related_topic_id
            WHERE dq.quest_date = ?
            ORDER BY dq.is_carryover DESC, dq.id ASC;
            """,
            (quest_date,),
        ).fetchall()

    return [dict(row) for row in rows]


def get_quest_by_id(quest_id: int, db_path: Path = DB_PATH) -> dict | None:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                id,
                quest_date,
                title,
                related_topic_id,
                target_count,
                current_count,
                unit,
                xp_reward,
                is_completed,
                is_carryover,
                xp_awarded
            FROM daily_quests
            WHERE id = ?;
            """,
            (quest_id,),
        ).fetchone()

    return dict(row) if row is not None else None


def create_quest(
    quest_date: str,
    title: str,
    target_count: int,
    unit: str = "question",
    xp_reward: int = 30,
    related_topic_id: str | None = None,
    is_carryover: int = 0,
    current_count: int = 0,
    db_path: Path = DB_PATH,
) -> int:
    if target_count <= 0:
        raise ValueError("Görev hedefi (target_count) pozitif olmalıdır.")
    if unit not in ("question", "minute"):
        raise ValueError(f"Geçersiz görev birimi: {unit}")
    if xp_reward < 0:
        raise ValueError("XP ödülü negatif olamaz.")
    if current_count < 0:
        raise ValueError("Mevcut ilerleme (current_count) negatif olamaz.")

    completed_flag = 1 if current_count >= target_count else 0

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO daily_quests (
                quest_date,
                title,
                related_topic_id,
                target_count,
                current_count,
                unit,
                xp_reward,
                is_completed,
                is_carryover,
                xp_awarded
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0);
            """,
            (
                quest_date,
                title,
                related_topic_id,
                target_count,
                current_count,
                unit,
                xp_reward,
                completed_flag,
                1 if is_carryover else 0,
            ),
        )
        return int(cursor.lastrowid)