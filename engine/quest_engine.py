# Dosya: engine/quest_engine.py
from datetime import date, timedelta
from pathlib import Path

from config import DB_PATH
from db.database import get_connection
from db.repositories.quest_repository import create_quest, get_quests_by_date
from engine.hunter_xp_engine import record_xp_event
from engine.topic_analyzer import analyze_topics_for_exam_type


def _previous_date_str(iso_date: str) -> str:
    parsed = date.fromisoformat(iso_date)
    return (parsed - timedelta(days=1)).isoformat()


def carry_over_unfinished_quests(
    target_date: str,
    db_path: Path = DB_PATH,
) -> list[int]:
    """
    Bir önceki günden kalan, henüz tamamlanmamış ve daha önce devretmemiş
    (is_carryover = 0) görevleri hedef güne tek seferlik devreder.
    İdempotenttir: aynı görev aynı hedef güne ikinci kez devretmez.
    """
    prev_date = _previous_date_str(target_date)
    created_ids: list[int] = []

    with get_connection(db_path) as conn:
        eligible_rows = conn.execute(
            """
            SELECT
                title,
                related_topic_id,
                target_count,
                current_count,
                unit,
                xp_reward
            FROM daily_quests
            WHERE quest_date = ?
              AND is_completed = 0
              AND is_carryover = 0
            ORDER BY id ASC;
            """,
            (prev_date,),
        ).fetchall()

        existing_carryovers = conn.execute(
            """
            SELECT title, related_topic_id, unit, target_count
            FROM daily_quests
            WHERE quest_date = ?
              AND is_carryover = 1;
            """,
            (target_date,),
        ).fetchall()

        existing_keys = {
            (
                str(r["title"]),
                r["related_topic_id"],
                str(r["unit"]),
                int(r["target_count"]),
            )
            for r in existing_carryovers
        }

        for row in eligible_rows:
            key = (
                str(row["title"]),
                row["related_topic_id"],
                str(row["unit"]),
                int(row["target_count"]),
            )
            if key in existing_keys:
                continue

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
                VALUES (?, ?, ?, ?, ?, ?, ?, 0, 1, 0);
                """,
                (
                    target_date,
                    str(row["title"]),
                    row["related_topic_id"],
                    int(row["target_count"]),
                    int(row["current_count"]),
                    str(row["unit"]),
                    1,
                ),
            )
            created_ids.append(int(cursor.lastrowid))
            existing_keys.add(key)

    return created_ids


def generate_daily_quests(
    quest_date: str | None = None,
    daily_question_goal: int = 40,
    db_path: Path = DB_PATH,
) -> list[dict]:
    """
    Belirtilen gün için günlük görevleri idempotent biçimde üretir:
    1. Önceki günden devreden (tek seferlik) görevleri taşır.
    2. O gün için zaten görev varsa tekrar üretmez.
    3. Avg5 önceliklerine göre yeni günlük görevler oluşturur (her görev 1 XP).
    """
    if daily_question_goal <= 0:
        raise ValueError("Günlük soru hedefi pozitif olmalıdır.")

    target_day = quest_date or date.today().isoformat()
    carry_over_unfinished_quests(target_date=target_day, db_path=db_path)

    existing = get_quests_by_date(quest_date=target_day, db_path=db_path)
    if existing:
        return existing

    tyt_ranked = analyze_topics_for_exam_type("TYT", db_path=db_path)
    ayt_ranked = analyze_topics_for_exam_type("AYT", db_path=db_path)

    candidates = sorted(
        tyt_ranked + ayt_ranked,
        key=lambda item: (-item.priority_score, -item.avg5, item.topic_id),
    )

    weak_topics = [c for c in candidates if c.priority_score > 0][:2]

    if weak_topics:
        first_target = max(10, int(round(daily_question_goal * 0.6)))
        create_quest(
            quest_date=target_day,
            title=f"{weak_topics[0].subject} - {weak_topics[0].topic_name} ({first_target} soru)",
            related_topic_id=weak_topics[0].topic_id,
            target_count=first_target,
            unit="question",
            xp_reward=1,
            is_carryover=0,
            db_path=db_path,
        )

        if len(weak_topics) > 1:
            second_target = max(10, daily_question_goal - first_target)
            create_quest(
                quest_date=target_day,
                title=f"{weak_topics[1].subject} - {weak_topics[1].topic_name} ({second_target} soru)",
                related_topic_id=weak_topics[1].topic_id,
                target_count=second_target,
                unit="question",
                xp_reward=1,
                is_carryover=0,
                db_path=db_path,
            )
    else:
        create_quest(
            quest_date=target_day,
            title=f"Genel Zindan Pratiği ({daily_question_goal} soru)",
            related_topic_id=None,
            target_count=daily_question_goal,
            unit="question",
            xp_reward=1,
            is_carryover=0,
            db_path=db_path,
        )

    create_quest(
        quest_date=target_day,
        title="Odak Konu Tekrarı ve Analiz (30 dk)",
        related_topic_id=weak_topics[0].topic_id if weak_topics else None,
        target_count=30,
        unit="minute",
        xp_reward=1,
        is_carryover=0,
        db_path=db_path,
    )

    return get_quests_by_date(quest_date=target_day, db_path=db_path)


def advance_quest_progress(
    quest_id: int,
    increment_by: int,
    db_path: Path = DB_PATH,
) -> dict:
  """
    Görev ilerlemesini artırır; hedef tamamlandığında görevi tamamlandı olarak
    işaretler ve günlük 10 XP sınırına bağlı olarak 1 XP ödülünü yalnızca bir kez verir.
    """
  if increment_by < 0:
    raise ValueError("İlerleme artışı negatif olamaz.")

  should_award_xp = False
  quest_date = ""

  with get_connection(db_path) as conn:
    row = conn.execute(
        """
            SELECT id, quest_date, target_count, current_count, is_completed, xp_awarded
            FROM daily_quests
            WHERE id = ?;
            """,
        (quest_id,),
    ).fetchone()

    if row is None:
      raise ValueError(f"Görev bulunamadı: quest_id={quest_id}")

    quest_date = str(row["quest_date"])
    target_count = int(row["target_count"])
    new_count = int(row["current_count"]) + increment_by
    completed_now = 1 if new_count >= target_count else int(row["is_completed"])
    already_awarded = int(row["xp_awarded"])

    conn.execute(
        """
            UPDATE daily_quests
            SET current_count = ?,
                is_completed = ?
            WHERE id = ?;
            """,
        (new_count, completed_now, quest_id),
    )

    if completed_now == 1 and already_awarded == 0:
      should_award_xp = True

  # İlk bağlantı kapandıktan sonra XP kaydını ayrı transaction olarak işle
  xp_result = None
  if should_award_xp:
    awarded_xp, daily_total = record_xp_event(
        source_type="quest",
        source_ref=f"quest:{quest_id}",
        task_count=1,
        event_date=quest_date,
        db_path=db_path,
    )
    with get_connection(db_path) as conn:
      conn.execute(
          """
                UPDATE daily_quests
                SET xp_awarded = 1
                WHERE id = ?;
                """,
          (quest_id,),
      )
    xp_result = {
        "awarded_xp": awarded_xp,
        "daily_total": daily_total,
    }

  with get_connection(db_path) as conn:
    updated_quest = dict(
        conn.execute(
            """
                SELECT
                    id, quest_date, title, related_topic_id,
                    target_count, current_count, unit, xp_reward,
                    is_completed, is_carryover, xp_awarded
                FROM daily_quests
                WHERE id = ?;
                """,
            (quest_id,),
        ).fetchone()
    )

  return {
      "quest": updated_quest,
      "xp_result": xp_result,
  }