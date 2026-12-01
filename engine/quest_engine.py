# Dosya: engine/quest_engine.py
from datetime import date, timedelta
from pathlib import Path

from config import DB_PATH
from db.database import get_connection
from db.repositories.quest_repository import create_quest, get_quests_by_date
from engine.hunter_xp_engine import DAILY_XP_CAP, get_daily_awarded_xp, record_xp_event
from engine.topic_analyzer import analyze_topics_for_exam_type
from engine.topic_history import format_tr_subject

_EXAM_NET_COLUMNS: dict[str, str] = {
    "Türkçe": "net_turkce",
    "Sosyal": "net_sosyal",
    "Matematik": "net_matematik",
    "Fen": "net_fen",
    "AYT Matematik": "net_ayt_mat",
    "Fizik": "net_ayt_fen",
}

_SUBJECT_ROOT_ALIASES: dict[str, set[str]] = {
    "türkçe": {"türkçe", "turkce", "turkish"},
    "matematik": {
        "matematik",
        "math",
        "mathematics",
        "ayt matematik",
        "tyt-matematik",
        "ayt-matematik",
    },
    "fizik": {"fizik", "physics", "tyt-fizik", "ayt-fizik"},
    "kimya": {"kimya", "chemistry", "chemisrty", "tyt-kimya", "ayt-kimya"},
    "biyoloji": {"biyoloji", "biology", "tyt-biyoloji", "ayt-biyoloji"},
    "tarih": {"tarih", "history", "tyt-tarih", "ayt-tarih"},
    "coğrafya": {
        "coğrafya",
        "cografya",
        "geography",
        "tyt-coğrafya",
        "ayt-coğrafya",
    },
    "felsefe": {"felsefe", "philosophy", "tyt-felsefe"},
    "din kültürü": {"din kültürü", "din", "religion", "tyt-din kültürü"},
    "edebiyat": {"edebiyat", "literature", "ayt-edebiyat"},
}


def _previous_date_str(iso_date: str) -> str:
    parsed = date.fromisoformat(iso_date)
    return (parsed - timedelta(days=1)).isoformat()


def _subject_matches(candidate_subject: str | None, target_subject: str | None) -> bool:
    cand_raw = (candidate_subject or "").strip().lower()
    targ_raw = (target_subject or "").strip().lower()
    if not cand_raw or not targ_raw:
        return False
    if cand_raw == targ_raw:
        return True

    cand_tr = format_tr_subject(candidate_subject).strip().lower()
    targ_tr = format_tr_subject(target_subject).strip().lower()
    if cand_tr == targ_tr:
        return True

    cand_base = cand_tr.removeprefix("tyt-").removeprefix("ayt-").strip()
    targ_base = targ_tr.removeprefix("tyt-").removeprefix("ayt-").strip()
    if cand_base and cand_base == targ_base:
        return True

    for aliases in _SUBJECT_ROOT_ALIASES.values():
        if (cand_raw in aliases or cand_base in aliases) and (
            targ_raw in aliases or targ_base in aliases
        ):
            return True

    return False


def _get_weakest_subjects_from_last_5_exams(
    db_path: Path = DB_PATH,
) -> list[tuple[str, float]]:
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
            averages.append((format_tr_subject(subj), avg_net))

    averages.sort(key=lambda item: (item[1], item[0]))
    return averages


def _pick_weak_topic_for_subject(
    subject: str,
    exclude_topic_ids: set[str] | None = None,
    db_path: Path = DB_PATH,
):
    excluded = exclude_topic_ids or set()
    all_candidates = (
        analyze_topics_for_exam_type("TYT", db_path=db_path)
        + analyze_topics_for_exam_type("AYT", db_path=db_path)
    )

    same_subject = [
        item for item in all_candidates if _subject_matches(item.subject, subject)
    ]
    same_subject.sort(
        key=lambda item: (-item.priority_score, -item.avg5, item.topic_id)
    )

    for item in same_subject:
        if str(item.topic_id) not in excluded:
            return item
    return None


def _pick_next_unseen_topic(
    ranked_topics: list,
    exclude_topic_ids: set[str],
):
    for item in ranked_topics:
        if str(item.topic_id) not in exclude_topic_ids:
            return item
    return ranked_topics[0] if ranked_topics else None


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


def _format_topic_label(topic) -> str:
    tr_subj = format_tr_subject(topic.subject, topic.exam_type)
    return f"[{tr_subj} | Son 5 Hata Ort: {float(topic.avg5):.2f}] {topic.topic_name}"


def _create_quest_if_unique(
    seen_signatures: set[tuple[str, str, int]],
    *,
    quest_date: str,
    title: str,
    related_topic_id: str | None,
    target_count: int,
    unit: str,
    xp_reward: int,
    is_carryover: int,
    db_path: Path,
) -> None:
    sig = (title.strip(), unit.strip(), int(target_count))
    if sig in seen_signatures:
        return
    create_quest(
        quest_date=quest_date,
        title=title,
        related_topic_id=related_topic_id,
        target_count=target_count,
        unit=unit,
        xp_reward=xp_reward,
        is_carryover=is_carryover,
        db_path=db_path,
    )
    seen_signatures.add(sig)


def generate_daily_quests(
    quest_date: str | None = None,
    daily_question_goal: int = 40,
    force_regenerate: bool = False,
    db_path: Path = DB_PATH,
) -> list[dict]:
    """
    Kullanıcının durumuna göre hedef odaklı günlük görevler üretir:
- Son 5 denemede net ortalaması diğer derslere göre en düşük olan dersten öncelikli görev verir.
- İlgili ders ve kendi eksik konusu üzerinden soru/çalışma hedefleri oluşturur (her görev 1 XP).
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

    seen_signatures: set[tuple[str, str, int]] = {
        (
            str(q.get("title") or "").strip(),
            str(q.get("unit") or "").strip(),
            int(q.get("target_count") or 0),
        )
        for q in existing
    }
    used_topic_ids: set[str] = set()

    weak_subjects = _get_weakest_subjects_from_last_5_exams(db_path=db_path)
    tyt_ranked = analyze_topics_for_exam_type("TYT", db_path=db_path)
    ayt_ranked = analyze_topics_for_exam_type("AYT", db_path=db_path)
    all_ranked = sorted(
        tyt_ranked + ayt_ranked,
        key=lambda item: (-item.priority_score, -item.avg5, item.topic_id),
    )

    first_q_target = max(15, int(round(daily_question_goal * 0.6)))
    second_q_target = max(10, daily_question_goal - first_q_target)

    # 1. Görev: En düşük net ortalamaya sahip dersin kendi eksik konusu
    first_topic = None
    if weak_subjects:
        lowest_subj, _lowest_avg = weak_subjects[0]
        first_topic = _pick_weak_topic_for_subject(
            lowest_subj,
            exclude_topic_ids=used_topic_ids,
            db_path=db_path,
        )
    if first_topic is None:
        first_topic = _pick_next_unseen_topic(all_ranked, used_topic_ids)

    if first_topic is not None:
        used_topic_ids.add(str(first_topic.topic_id))
        _create_quest_if_unique(
            seen_signatures,
            quest_date=target_day,
            title=f"{_format_topic_label(first_topic)} ({first_q_target} soru)",
            related_topic_id=first_topic.topic_id,
            target_count=first_q_target,
            unit="question",
            xp_reward=1,
            is_carryover=0,
            db_path=db_path,
        )

    # 2. Görev: İkinci en zayıf dersin kendi eksik konusu veya sıradaki farklı konu
    second_topic = None
    if len(weak_subjects) > 1:
        second_subj, _second_avg = weak_subjects[1]
        second_topic = _pick_weak_topic_for_subject(
            second_subj,
            exclude_topic_ids=used_topic_ids,
            db_path=db_path,
        )
    if second_topic is None:
        second_topic = _pick_next_unseen_topic(all_ranked, used_topic_ids)

    if second_topic is not None:
        used_topic_ids.add(str(second_topic.topic_id))
        _create_quest_if_unique(
            seen_signatures,
            quest_date=target_day,
            title=f"{_format_topic_label(second_topic)} ({second_q_target} soru)",
            related_topic_id=second_topic.topic_id,
            target_count=second_q_target,
            unit="question",
            xp_reward=1,
            is_carryover=0,
            db_path=db_path,
        )

    # 3. Görev: Odak konu tekrarı (dakika) — mümkün olduğunca farklı bir konu
    focus_topic = None
    if weak_subjects:
        focus_topic = _pick_weak_topic_for_subject(
            weak_subjects[0][0],
            exclude_topic_ids=used_topic_ids,
            db_path=db_path,
        )
    if focus_topic is None:
        focus_topic = _pick_next_unseen_topic(all_ranked, used_topic_ids)

    if focus_topic is not None:
        used_topic_ids.add(str(focus_topic.topic_id))
        tr_focus_subj = format_tr_subject(focus_topic.subject, focus_topic.exam_type)
        _create_quest_if_unique(
            seen_signatures,
            quest_date=target_day,
            title=f"[{tr_focus_subj}] {focus_topic.topic_name} — Konu Tekrarı (25 dk)",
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