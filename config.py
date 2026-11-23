from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "app.db"

TYT_QUESTION_COUNTS: dict[str, int] = {
    "turkce": 40,
    "sosyal": 20,
    "matematik": 40,
    "fen": 20,
}

AYT_QUESTION_COUNTS: dict[str, int] = {
    "ayt_mat": 40,
    "ayt_fen": 40,
}

REASON_MULTIPLIERS: dict[str, float] = {
    "konu_eksigi": 1.3,
    "sure_yetmedi": 1.1,
    "dikkat_hatasi": 1.0,
    "supheli_dogru": 0.9,
}

RANK_THRESHOLDS: list[tuple[str, int, int | None]] = [
    ("E", 1, 4),
    ("D", 5, 9),
    ("C", 10, 19),
    ("B", 20, 34),
    ("A", 35, 49),
    ("S", 50, None),
]