# Dosya: db/schema.py
from pathlib import Path

from config import DB_PATH
from db.database import get_connection

SCHEMA_STATEMENTS: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS exams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        exam_type TEXT NOT NULL CHECK (exam_type IN ('TYT', 'AYT')),
        exam_date TEXT NOT NULL,
        net_turkce REAL,
        net_sosyal REAL,
        net_matematik REAL,
        net_fen REAL,
        net_ayt_mat REAL,
        net_ayt_fen REAL,
        total_net REAL NOT NULL,
        notes TEXT
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS topics (
        id TEXT PRIMARY KEY,
        exam_type TEXT NOT NULL CHECK (exam_type IN ('TYT', 'AYT')),
        subject TEXT NOT NULL,
        topic_name TEXT NOT NULL,
        weight REAL NOT NULL DEFAULT 1.0
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS exam_mistakes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_id INTEGER NOT NULL,
        topic_id TEXT NOT NULL,
        wrong_count INTEGER NOT NULL DEFAULT 0 CHECK (wrong_count >= 0),
        blank_count INTEGER NOT NULL DEFAULT 0 CHECK (blank_count >= 0),
        suspect_correct_count INTEGER NOT NULL DEFAULT 0 CHECK (suspect_correct_count >= 0),
        FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
        FOREIGN KEY (topic_id) REFERENCES topics(id) ON DELETE RESTRICT,
        UNIQUE (exam_id, topic_id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS mistake_reasons (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_mistake_id INTEGER NOT NULL,
        reason TEXT NOT NULL CHECK (
            reason IN ('konu_eksigi', 'dikkat_hatasi', 'sure_yetmedi', 'supheli_dogru')
        ),
        FOREIGN KEY (exam_mistake_id) REFERENCES exam_mistakes(id) ON DELETE CASCADE,
        UNIQUE (exam_mistake_id, reason)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS targets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_type TEXT NOT NULL CHECK (exam_type IN ('TYT', 'AYT')),
        program_name TEXT NOT NULL,
        target_rank INTEGER,
        target_net REAL NOT NULL,
        source TEXT NOT NULL DEFAULT 'local',
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS daily_quests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        quest_date TEXT NOT NULL,
        title TEXT NOT NULL,
        related_topic_id TEXT,
        target_count INTEGER NOT NULL CHECK (target_count > 0),
        current_count INTEGER NOT NULL DEFAULT 0 CHECK (current_count >= 0),
        unit TEXT NOT NULL CHECK (unit IN ('question', 'minute')),
        xp_reward INTEGER NOT NULL CHECK (xp_reward >= 0),
        is_completed INTEGER NOT NULL DEFAULT 0 CHECK (is_completed IN (0, 1)),
        is_carryover INTEGER NOT NULL DEFAULT 0 CHECK (is_carryover IN (0, 1)),
        xp_awarded INTEGER NOT NULL DEFAULT 0 CHECK (xp_awarded IN (0, 1)),
        FOREIGN KEY (related_topic_id) REFERENCES topics(id) ON DELETE SET NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS hunter_status (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        total_xp INTEGER NOT NULL DEFAULT 0 CHECK (total_xp >= 0),
        level INTEGER NOT NULL DEFAULT 1 CHECK (level >= 1),
        rank TEXT NOT NULL DEFAULT 'E'
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS xp_transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        quest_id INTEGER NOT NULL UNIQUE,
        amount INTEGER NOT NULL CHECK (amount >= 0),
        created_at TEXT NOT NULL,
        FOREIGN KEY (quest_id) REFERENCES daily_quests(id) ON DELETE CASCADE
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS user_data (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS practice_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_type TEXT NOT NULL CHECK (session_type IN ('BRANS', 'TEST')),
        subject TEXT NOT NULL,
        title TEXT NOT NULL,
        session_date TEXT NOT NULL,
        correct_count INTEGER NOT NULL DEFAULT 0 CHECK (correct_count >= 0),
        wrong_count INTEGER NOT NULL DEFAULT 0 CHECK (wrong_count >= 0),
        blank_count INTEGER NOT NULL DEFAULT 0 CHECK (blank_count >= 0),
        net_score REAL NOT NULL DEFAULT 0.0,
        accuracy_rate REAL NOT NULL DEFAULT 0.0
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS practice_mistakes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER NOT NULL,
        topic_id TEXT NOT NULL,
        outcome_type TEXT NOT NULL CHECK (outcome_type IN ('YANLIS', 'BOS')),
        item_order INTEGER NOT NULL CHECK (item_order >= 1),
        reason TEXT NOT NULL CHECK (
            reason IN ('konu_eksigi', 'dikkat_hatasi', 'sure_yetmedi', 'supheli_dogru')
        ),
        FOREIGN KEY (session_id) REFERENCES practice_sessions(id) ON DELETE CASCADE,
        FOREIGN KEY (topic_id) REFERENCES topics(id) ON DELETE RESTRICT
    );
    """,
]


def initialize_database(db_path: Path = DB_PATH) -> None:
    target_path = Path(db_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    with get_connection(target_path) as conn:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)

        # Tek satırlı avcı durumunu yalnızca yoksa oluştur; mevcut veriyi asla ezme.
        conn.execute(
            """
            INSERT OR IGNORE INTO hunter_status (id, total_xp, level, rank)
            VALUES (1, 0, 1, 'E');
            """
        )
        conn.commit()


if __name__ == "__main__":
    initialize_database()
    print(f"Veritabanı hazır: {DB_PATH}")