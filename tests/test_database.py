import sqlite3
from pathlib import Path

import pytest

from db.database import get_connection
from db.schema import initialize_database


def test_initialize_database_is_idempotent_and_preserves_data(tmp_path: Path) -> None:
    db_path = tmp_path / "test_app.db"

    initialize_database(db_path)

    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE hunter_status
            SET total_xp = 250, level = 3, rank = 'E'
            WHERE id = 1;
            """
        )

    # İkinci başlatma mevcut veriyi ezmemeli
    initialize_database(db_path)

    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT total_xp, level, rank FROM hunter_status WHERE id = 1;"
        ).fetchone()

    assert row is not None
    assert row["total_xp"] == 250
    assert row["level"] == 3
    assert row["rank"] == "E"


def test_foreign_keys_enforced_and_cascade_delete_works(tmp_path: Path) -> None:
    db_path = tmp_path / "test_fk.db"
    initialize_database(db_path)

    # Olmayan topic_id ile hata kaydı eklenememeli
    with pytest.raises(sqlite3.IntegrityError):
        with get_connection(db_path) as conn:
            conn.execute(
                """
                INSERT INTO exams (title, exam_type, exam_date, total_net)
                VALUES ('Deneme 1', 'TYT', '2026-11-23', 75.0);
                """
            )
            conn.execute(
                """
                INSERT INTO exam_mistakes (exam_id, topic_id, wrong_count, blank_count, suspect_correct_count)
                VALUES (1, 'YOK_KONU', 2, 1, 0);
                """
            )

    # Geçerli konu + deneme + hata + sebep kaydı ve cascade silme
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO topics (id, exam_type, subject, topic_name, weight)
            VALUES ('TYT_MAT_PROB', 'TYT', 'Mathematics', 'Problems', 1.2);
            """
        )
        cur = conn.execute(
            """
            INSERT INTO exams (title, exam_type, exam_date, net_matematik, total_net)
            VALUES ('Deneme 2', 'TYT', '2026-11-24', 28.5, 80.0);
            """
        )
        exam_id = cur.lastrowid

        m_cur = conn.execute(
            """
            INSERT INTO exam_mistakes (exam_id, topic_id, wrong_count, blank_count, suspect_correct_count)
            VALUES (?, 'TYT_MAT_PROB', 3, 1, 0);
            """,
            (exam_id,),
        )
        mistake_id = m_cur.lastrowid

        conn.execute(
            """
            INSERT INTO mistake_reasons (exam_mistake_id, reason)
            VALUES (?, 'konu_eksigi'), (?, 'sure_yetmedi');
            """,
            (mistake_id, mistake_id),
        )

        # Deneme silindiğinde bağlı hata ve sebep kayıtları da silinmeli
        conn.execute("DELETE FROM exams WHERE id = ?;", (exam_id,))

        mistake_count = conn.execute("SELECT COUNT(*) AS c FROM exam_mistakes;").fetchone()["c"]
        reason_count = conn.execute("SELECT COUNT(*) AS c FROM mistake_reasons;").fetchone()["c"]

    assert mistake_count == 0
    assert reason_count == 0