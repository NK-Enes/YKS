# Dosya: engine/hunter_xp_engine.py
from datetime import datetime
from pathlib import Path

from config import DB_PATH
from db.database import get_connection

DAILY_XP_CAP = 10.0
_XP_LEDGER_READY = False


def ensure_xp_ledger_table(conn) -> None:
  """Günlük 10 XP tavanını doğru uygulamak için XP işlem kayıt tablosu."""
  global _XP_LEDGER_READY
  if _XP_LEDGER_READY:
    return

  conn.execute("""
        CREATE TABLE IF NOT EXISTS hunter_xp_ledger (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_type TEXT NOT NULL,
            source_ref TEXT NOT NULL,
            raw_xp REAL NOT NULL,
            awarded_xp REAL NOT NULL,
            day_key TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """)
  conn.commit()
  _XP_LEDGER_READY = True


def calculate_raw_xp(
    source_type: str,
    minutes: float = 0.0,
    question_count: int = 0,
    task_count: int = 1,
) -> float:
  """
    Kaynak türüne göre ham XP üretir:
      - 'study_minutes': 1 XP = 1 saat (minutes / 60.0)
      - 'exam_full': TYT / AYT denemesi -> 2.0 XP
      - 'exam_branch': Branş denemesi -> 1.0 XP
      - 'test_questions': 100 soru = 1 XP (question_count / 100.0)
      - 'quest': Her görev = 1.0 XP (task_count * 1.0)
    """
  st = (source_type or "").strip().lower()
  if st == "study_minutes":
    return round(max(0.0, float(minutes)) / 60.0, 4)
  if st in ("exam_full", "tyt", "ayt"):
    return 2.0
  if st in ("exam_branch", "brans", "branş"):
    return 1.0
  if st in ("test_questions", "test"):
    return round(max(0.0, float(question_count)) / 100.0, 4)
  if st in ("quest", "gorev", "görev"):
    return round(max(0, int(task_count)) * 1.0, 4)
  return 0.0


def get_daily_awarded_xp(
    day_key: str | None = None, db_path: Path = DB_PATH
) -> float:
  """Belirtilen gün (varsayılan bugün) için verilen toplam XP (max 10.0)."""
  target_day = day_key or datetime.now().strftime("%Y-%m-%d")
  with get_connection(db_path) as conn:
    ensure_xp_ledger_table(conn)
    row = conn.execute(
        """
            SELECT COALESCE(SUM(awarded_xp), 0.0)
            FROM hunter_xp_ledger
            WHERE day_key = ?
            """,
        (target_day,),
    ).fetchone()
  return round(min(DAILY_XP_CAP, float(row[0] or 0.0)), 4)


def record_xp_event(
    source_type: str,
    source_ref: str,
    minutes: float = 0.0,
    question_count: int = 0,
    task_count: int = 1,
    event_date: str | None = None,
    db_path: Path = DB_PATH,
) -> tuple[float, float]:
  """
    Ham XP'yi hesaplar, günlük 10 XP sınırına göre verilecek XP'yi belirler ve kaydeder.
    Döner: (awarded_xp, daily_total_after)
    """
  raw_xp = calculate_raw_xp(
      source_type=source_type,
      minutes=minutes,
      question_count=question_count,
      task_count=task_count,
  )
  day_key = (event_date or datetime.now().strftime("%Y-%m-%d"))[:10]
  now_iso = datetime.now().isoformat(timespec="seconds")

  with get_connection(db_path) as conn:
    ensure_xp_ledger_table(conn)
    already_today = float(
        conn.execute(
            "SELECT COALESCE(SUM(awarded_xp), 0.0) FROM hunter_xp_ledger WHERE day_key = ?",
            (day_key,),
        ).fetchone()[0]
        or 0.0
    )
    remaining_cap = max(0.0, DAILY_XP_CAP - already_today)
    awarded_xp = round(min(raw_xp, remaining_cap), 4)

    conn.execute(
        """
            INSERT INTO hunter_xp_ledger
                (source_type, source_ref, raw_xp, awarded_xp, day_key, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
        (source_type, source_ref, raw_xp, awarded_xp, day_key, now_iso),
    )
    conn.commit()

    new_daily_total = round(min(DAILY_XP_CAP, already_today + awarded_xp), 4)

  return awarded_xp, new_daily_total


def get_total_awarded_xp(db_path: Path = DB_PATH) -> float:
  """Tüm zamanlarda kazanılan toplam XP (her gün max 10 XP kuralıyla yazılmış kayıtlar)."""
  with get_connection(db_path) as conn:
    ensure_xp_ledger_table(conn)
    row = conn.execute(
        "SELECT COALESCE(SUM(awarded_xp), 0.0) FROM hunter_xp_ledger"
    ).fetchone()
  return round(float(row[0] or 0.0), 2)