# Dosya: engine/quest_engine.py
from datetime import date, timedelta
from pathlib import Path

from config import DB_PATH
from db.database import get_connection
from db.repositories.quest_repository import create_quest, get_quests_by_date
from engine.hunter_xp_engine import DAILY_XP_CAP, get_daily_awarded_xp, record_xp_event
from engine.topic_analyzer import analyze_topics_for_exam_type

_EXAM_NET_COLUMNS: dict[str, str] = {
    "Türkçe": "net_turkce",
    "Sosyal": "net_sosyal",
    "Matematik": "net_matematik",
    "Fen": "net_fen",
    "AYT Matematik": "net_ayt_mat",
    "Fizik": "net_ayt_fen",
}


def _previous_date_str(iso_date: str) -> str:
    parsed = date.fromisoformat(iso_date)
    return (parsed - timedelta(days=1)).isoformat()


def _get_weakest_subjects_from_last_5_exams(db_path: Path = DB_PATH) -> list[tuple[str, float]]:
    """
    Son 5 denemedeki ders net ortalamalarını hesaplar ve en düşük netli dersleri
    (ders_adi, ortalama_net) şeklinde artan sırada döndürür.
    """
    with get_connection(db_path) as conn:
        table_exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='exams';"
        ).fetchone()
        if not table_exists:
            return []

        existing_cols = {
            row[1] for row in conn.execute("PRAGMA table_info(exams);").fetchall()
        }
        available_map = {
            subj: col for subj, col in _EXAM_NET_COLUMNS.items() if col in existing_cols
        }
        if not available_map:
            return []

        select_cols = ", ".join(available_map.values())
        rows = conn.execute(
            f"""
            SELECT {select_cols}
            FROM exams
            ORDER BY exam_date DESC, id DESC
            LIMIT 5;
            """
        ).fetchall()

    if not rows:
        return []

    averages: list[tuple[str, float]] = []
    for subj, col in available_map.items():
        vals = [float(r[col]) for r in rows if r[col] is not None]
        if vals:
            avg_net = round(sum(vals) / len(vals), 2)
            averages.append((subj, avg_net))

    averages.sort(key=lambda item: (item[1], item[0]))
    return averages


def _pick_weak_topic_for_subject(subject: str, db_path: Path = DB_PATH):
    """
    Verilen ders için öncelik puanı en yüksek (en eksik) konuyu seçer.
    Önce TYT/AYT analiz listesindeki en zayıf konuya, yoksa genel zayıf konulara bakar.
    """
    subj_lower = subject.strip().lower()
    all_candidates = (
        analyze_topics_for_exam_type("TYT", db_path=db_path)
        + analyze_topics_for_exam_type("AYT", db_path=db_path)
    )

    same_subject = [
        item for item in all_candidates
        if (item.subject or "").strip().lower() == subj_lower
    ]
    same_subject.sort(key=lambda item: (-item.priority_score, item.avg5, item.topic_id))
    if same_subject:
        return same_subject[0]

    ranked_any = sorted(
        all_candidates,
        key=lambda item: (-item.priority_score, item.avg5, item.topic_id),
    )
    return ranked_any[0] if ranked_any else None


def carry_over_unfinished_quests(
    target_date: str,
    db_path: Path = DB_PATH,
) -> list[int]:
    """
    Bir önceki günden kalan, henüz tamamlanmamış ve daha önce devretmemiş
    (is_carryover = 0) görevleri hedef güne tek seferlik devreder.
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
    force_regenerate: bool = False,
    db_path: Path = DB_PATH,
) -> list[dict]:
    """
    Kullanıcının durumuna göre hedef odaklı günlük görevler üretir:
    - Son 5 denemede net ortalaması diğer derslere göre en düşük olan dersten öncelikli görev verir.
    - İlgili ders ve eksik konu üzerinden soru/çalışma hedefleri oluşturur (her görev 1 XP).
    - force_regenerate=True ise o günün tamamlanmamış görevlerini yenileyerek güncel zayıf
      ders ve konulara göre yeniden oluşturur.
    """
    if daily_question_goal <= 0:
        raise ValueError("Günlük soru hedefi pozitif olmalıdır.")

    target_day = quest_date or date.today().isoformat()
    carry_over_unfinished_quests(target_date=target_day, db_path=db_path)

    if force_regenerate:
        with get_connection(db_path) as conn:
            conn.execute(
                """
                DELETE FROM daily_quests
                WHERE quest_date = ?
                  AND is_completed = 0
                  AND is_carryover = 0;
                """,
                (target_day,),
            )

    existing = get_quests_by_date(quest_date=target_day, db_path=db_path)
    if existing and not force_regenerate:
        return existing

    weak_subjects = _get_weakest_subjects_from_last_5_exams(db_path=db_path)

    # 1. Görev: Son 5 denemede en düşük net ortalamaya sahip ders + eksik konu
    if weak_subjects:
        lowest_subj, lowest_avg = weak_subjects[0]
        lowest_topic = _pick_weak_topic_for_subject(lowest_subj, db_path=db_path)
        q_target = max(15, int(round(daily_question_goal * 0.6)))
        topic_label = lowest_topic.topic_name if lowest_topic else "Eksik Konu Soru Kampı"
        topic_id = lowest_topic.topic_id if lowest_topic else None

        create_quest(
            quest_date=target_day,
            title=f"[{lowest_subj} | Son 5 Ort: {lowest_avg:.2f}] {topic_label} ({q_target} soru)",
            related_topic_id=topic_id,
            target_count=q_target,
            unit="question",
            xp_reward=1,
            is_carryover=0,
            db_path=db_path,
        )

    # 2. Görev: İkinci en zayıf ders veya en yüksek öncelikli eksik konu
    tyt_ranked = analyze_topics_for_exam_type("TYT", db_path=db_path)
    ayt_ranked = analyze_topics_for_exam_type("AYT", db_path=db_path)
    all_ranked = sorted(
        tyt_ranked + ayt_ranked,
        key=lambda item: (-item.priority_score, item.avg5, item.topic_id),
    )

    if len(weak_subjects) > 1:
        second_subj, second_avg = weak_subjects[1]
        second_topic = _pick_weak_topic_for_subject(second_subj, db_path=db_path)
        rem_q = max(10, daily_question_goal - max(15, int(round(daily_question_goal * 0.6))))
        second_topic_name = second_topic.topic_name if second_topic else "Konu Pekiştirme"
        second_topic_id = second_topic.topic_id if second_topic else None

        create_quest(
            quest_date=target_day,
            title=f"[{second_subj} | Son 5 Ort: {second_avg:.2f}] {second_topic_name} ({rem_q} soru)",
            related_topic_id=second_topic_id,
            target_count=rem_q,
            unit="question",
            xp_reward=1,
            is_carryover=0,
            db_path=db_path,
        )
    elif all_ranked:
        top_weak = all_ranked[0]
        create_quest(
            quest_date=target_day,
            title=f"[{top_weak.subject}] {top_weak.topic_name} ({daily_question_goal} soru)",
            related_topic_id=top_weak.topic_id,
            target_count=daily_question_goal,
            unit="question",
            xp_reward=1,
            is_carryover=0,
            db_path=db_path,
        )

    # 3. Görev: En zayıf dersin eksik konusu üzerinden odak konu tekrarı (dakika)
    focus_topic = (
        _pick_weak_topic_for_subject(weak_subjects[0][0], db_path=db_path)
        if weak_subjects
        else (all_ranked[0] if all_ranked else None)
    )
    if focus_topic:
        create_quest(
            quest_date=target_day,
            title=f"[{focus_topic.subject}] {focus_topic.topic_name} — Konu Tekrarı (25 dk)",
            related_topic_id=focus_topic.topic_id,
            target_count=25,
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


def get_quest_day_stats(quest_date: str, db_path: Path = DB_PATH) -> dict:
    quests = get_quests_by_date(quest_date=quest_date, db_path=db_path)
    total = len(quests)
    completed = sum(1 for q in quests if int(q.get("is_completed") or 0) == 1)
    daily_xp = get_daily_awarded_xp(day_key=quest_date, db_path=db_path)
    return {
        "total": total,
        "completed": completed,
        "daily_xp": daily_xp,
        "daily_cap": DAILY_XP_CAP,
    }