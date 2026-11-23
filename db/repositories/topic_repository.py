from dataclasses import dataclass
from pathlib import Path

from config import DB_PATH
from db.database import get_connection


@dataclass(frozen=True)
class TopicSeed:
    id: str
    exam_type: str
    subject: str
    topic_name: str
    weight: float = 1.0


DEFAULT_TOPICS: list[TopicSeed] = [
    # TYT - Turkish
    TopicSeed("TYT_TUR_SOZCUKTE_ANLAM", "TYT", "Turkish", "Meaning of Words", 1.0),
    TopicSeed("TYT_TUR_CUMLEDE_ANLAM", "TYT", "Turkish", "Sentence Meaning", 1.0),
    TopicSeed("TYT_TUR_PARAGRAF", "TYT", "Turkish", "Paragraph", 1.4),
    TopicSeed("TYT_TUR_DIL_BILGISI", "TYT", "Turkish", "Grammar", 1.1),
    # TYT - Mathematics
    TopicSeed("TYT_MAT_TEMEL_KAVRAMLAR", "TYT", "Mathematics", "Basic Concepts", 1.1),
    TopicSeed("TYT_MAT_SAYILAR", "TYT", "Mathematics", "Numbers", 1.1),
    TopicSeed("TYT_MAT_PROBLEMLER", "TYT", "Mathematics", "Problems", 1.4),
    TopicSeed("TYT_MAT_FONKSIYON_MANTIK", "TYT", "Mathematics", "Functions & Logic", 1.0),
    TopicSeed("TYT_MAT_OLASILIK_PERM", "TYT", "Mathematics", "Permutations & Probability", 1.0),
    TopicSeed("TYT_MAT_GEOMETRI", "TYT", "Mathematics", "Geometry", 1.2),
    # TYT - Science (Physics, Chemistry, Biology)
    TopicSeed("TYT_FEN_FIZIK_OPTIK_DALGA", "TYT", "Science", "Physics - Optics & Waves", 1.0),
    TopicSeed("TYT_FEN_FIZIK_MEKANIK_ELEKTRIK", "TYT", "Science", "Physics - Mechanics & Electricity", 1.1),
    TopicSeed("TYT_FEN_KIMYA_GENEL", "TYT", "Science", "Chemistry - Core Topics", 1.0),
    TopicSeed("TYT_FEN_BIYOLOJI_GENEL", "TYT", "Science", "Biology - Core Topics", 1.0),
    # TYT - Social Sciences
    TopicSeed("TYT_SOS_TARIH", "TYT", "Social Sciences", "History", 1.0),
    TopicSeed("TYT_SOS_COKRAFYA", "TYT", "Social Sciences", "Geography", 1.0),
    TopicSeed("TYT_SOS_FELSEFE", "TYT", "Social Sciences", "Philosophy", 0.9),
    TopicSeed("TYT_SOS_DIN", "TYT", "Social Sciences", "Religion", 0.9),
    # AYT - Mathematics
    TopicSeed("AYT_MAT_POLINOM_PARABOL_ESITSIZLIK", "AYT", "Mathematics", "Polynomials, Parabolas & Inequalities", 1.0),
    TopicSeed("AYT_MAT_LOGARITMA_DIZILER", "AYT", "Mathematics", "Logarithms & Sequences", 1.1),
    TopicSeed("AYT_MAT_TRIGONOMETRI", "AYT", "Mathematics", "Trigonometry", 1.3),
    TopicSeed("AYT_MAT_LIMIT_SUREKLILIK", "AYT", "Mathematics", "Limits & Continuity", 1.1),
    TopicSeed("AYT_MAT_TUREV", "AYT", "Mathematics", "Derivatives", 1.4),
    TopicSeed("AYT_MAT_INTEGRAL", "AYT", "Mathematics", "Integrals", 1.4),
    TopicSeed("AYT_MAT_ANALITIK_GEOMETRI", "AYT", "Mathematics", "Analytic Geometry", 1.1),
    # AYT - Science (Physics, Chemistry, Biology)
    TopicSeed("AYT_FEN_FIZIK_KUVVET_HAREKET", "AYT", "Science", "Physics - Forces & Motion", 1.2),
    TopicSeed("AYT_FEN_FIZIK_ELEKTRIK_MANYETIZMA", "AYT", "Science", "Physics - Electricity & Magnetism", 1.2),
    TopicSeed("AYT_FEN_FIZIK_MODERN", "AYT", "Science", "Physics - Modern Physics", 1.0),
    TopicSeed("AYT_FEN_KIMYA_TERMODINAMIK_DENGE", "AYT", "Science", "Chemistry - Thermodynamics & Equilibrium", 1.2),
    TopicSeed("AYT_FEN_KIMYA_ORGANIK", "AYT", "Science", "Chemistry - Organic Chemistry", 1.2),
    TopicSeed("AYT_FEN_BIYOLOJI_SISTEMLER", "AYT", "Science", "Biology - Human Systems", 1.2),
    TopicSeed("AYT_FEN_BIYOLOJI_GENETIK_EKOLOJI", "AYT", "Science", "Biology - Genetics & Ecology", 1.1),
]


def seed_topics(
    topics: list[TopicSeed] | None = None,
    db_path: Path = DB_PATH,
) -> int:
    """Eksik konuları veritabanına ekler; mevcut kayıtları veya ağırlıkları değiştirmez."""
    items = topics if topics is not None else DEFAULT_TOPICS
    inserted = 0

    with get_connection(db_path) as conn:
        for topic in items:
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO topics (id, exam_type, subject, topic_name, weight)
                VALUES (?, ?, ?, ?, ?);
                """,
                (topic.id, topic.exam_type, topic.subject, topic.topic_name, topic.weight),
            )
            if cursor.rowcount > 0:
                inserted += 1

    return inserted


def get_topics_by_exam_type(
    exam_type: str,
    db_path: Path = DB_PATH,
) -> list[dict]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, exam_type, subject, topic_name, weight
            FROM topics
            WHERE exam_type = ?
            ORDER BY subject ASC, topic_name ASC;
            """,
            (exam_type,),
        ).fetchall()

    return [dict(row) for row in rows]


def get_topic_by_id(
    topic_id: str,
    db_path: Path = DB_PATH,
) -> dict | None:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, exam_type, subject, topic_name, weight
            FROM topics
            WHERE id = ?;
            """,
            (topic_id,),
        ).fetchone()

    return dict(row) if row is not None else None


def update_topic_weight(
    topic_id: str,
    weight: float,
    db_path: Path = DB_PATH,
) -> bool:
    if weight <= 0:
        raise ValueError("Konu ağırlığı sıfırdan büyük olmalıdır.")

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE topics
            SET weight = ?
            WHERE id = ?;
            """,
            (weight, topic_id),
        )
        return cursor.rowcount > 0