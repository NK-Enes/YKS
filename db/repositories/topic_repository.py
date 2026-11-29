# Dosya: db/repositories/topic_repository.py (sonuna eklenecek fonksiyon)
import json
from pathlib import Path

from config import DB_PATH
from db.database import get_connection


def seed_topics(
    db_path: Path = DB_PATH,
    topics_json_path: str | Path = "data/topics.json",
) -> int:
    """
    `topics` tablosu boşsa konuları idempotent olarak veritabanına yükler.
    Döner: eklenen konu sayısı.
    """
    with get_connection(db_path) as conn:
        table_info = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='topics';"
        ).fetchone()
        if not table_info:
            return 0

        existing_count = int(
            conn.execute("SELECT COUNT(*) FROM topics;").fetchone()[0] or 0
        )
        if existing_count > 0:
            return 0

        json_file = Path(topics_json_path)
        if not json_file.is_absolute():
            json_file = Path(__file__).resolve().parents[2] / topics_json_path

        if not json_file.exists():
            return 0

        raw_data = json.loads(json_file.read_text(encoding="utf-8"))
        records = raw_data.get("topics", raw_data) if isinstance(raw_data, dict) else raw_data
        if not isinstance(records, list) or not records:
            return 0

        cols = {
            row[1] for row in conn.execute("PRAGMA table_info(topics);").fetchall()
        }

        inserted = 0
        for item in records:
            if not isinstance(item, dict):
                continue

            topic_id = str(item.get("id") or item.get("topic_id") or item.get("code") or "").strip()
            subject = str(item.get("subject") or item.get("ders") or "").strip()
            topic_name = str(
                item.get("topic_name") or item.get("name") or item.get("konu") or ""
            ).strip()
            exam_type = str(item.get("exam_type") or item.get("sinav_turu") or "TYT").strip().upper()
            weight = float(item.get("weight") or item.get("agirlik") or 1.0)

            if not topic_name:
                continue

            row_payload: dict[str, object] = {}
            if "id" in cols and topic_id:
                row_payload["id"] = topic_id
            elif "topic_id" in cols and topic_id:
                row_payload["topic_id"] = topic_id

            if "subject" in cols:
                row_payload["subject"] = subject
            if "topic_name" in cols:
                row_payload["topic_name"] = topic_name
            elif "name" in cols:
                row_payload["name"] = topic_name
            if "exam_type" in cols:
                row_payload["exam_type"] = exam_type
            if "weight" in cols:
                row_payload["weight"] = weight

            if not row_payload:
                continue

            col_names = ", ".join(row_payload.keys())
            placeholders = ", ".join(["?"] * len(row_payload))
            conn.execute(
                f"INSERT OR IGNORE INTO topics ({col_names}) VALUES ({placeholders});",
                tuple(row_payload.values()),
            )
            inserted += 1

        conn.commit()
        return inserted