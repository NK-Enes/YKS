from dataclasses import dataclass
from pathlib import Path
from config import DB_PATH, REASON_MULTIPLIERS
from db.database import get_connection


@dataclass(frozen=True)
class TopicAnalysisResult:
    topic_id: str
    exam_type: str
    subject: str
    topic_name: str
    weight: float
    avg5: float
    avg10: float
    priority_score: float
    classification: str


def calculate_exam_mistake_score(
    wrong_count: int,
    blank_count: int,
    suspect_correct_count: int,
    reasons: list[str] | tuple[str, ...] = (),
) -> float:
    """Tek bir denemedeki tek bir konu için hata puanını hesaplar."""
    base_score = (
        wrong_count * 1.0
        + blank_count * 0.5
        + suspect_correct_count * 0.4
    )

    if not reasons:
        avg_multiplier = 1.0
    else:
        multipliers = [REASON_MULTIPLIERS[r] for r in reasons if r in REASON_MULTIPLIERS]
        avg_multiplier = sum(multipliers) / len(multipliers) if multipliers else 1.0

    return round(base_score * avg_multiplier, 4)


def _get_practice_topic_scores(
    conn,
    valid_topic_keys: dict[str, str],
) -> dict[str, float]:
    """
    `practice_mistakes` tablosundaki TEST / BRANŞ kayıtlarından konu bazında
    hata puanı üretir ve `topics.id` anahtarına eşler.
    """
    scores_by_tid: dict[str, float] = {}

    tbl = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='practice_mistakes';"
    ).fetchone()
    if not tbl or not valid_topic_keys:
        return scores_by_tid

    cols = {r[1] for r in conn.execute("PRAGMA table_info(practice_mistakes);").fetchall()}
    if "topic_id" not in cols or "outcome_type" not in cols:
        return scores_by_tid

    reason_expr = "COALESCE(reason, '')" if "reason" in cols else "''"
    rows = conn.execute(
        f"""
        SELECT
            topic_id,
            UPPER(TRIM(COALESCE(outcome_type, ''))) AS outcome,
            {reason_expr} AS reason
        FROM practice_mistakes
        WHERE TRIM(COALESCE(topic_id, '')) != '';
        """
    ).fetchall()

    for row in rows:
        raw_tid = str(row["topic_id"] or "").strip()
        matched_tid = valid_topic_keys.get(raw_tid) or valid_topic_keys.get(raw_tid.lower())
        if not matched_tid:
            continue

        outcome = str(row["outcome"] or "").strip().upper()
        w_cnt = 1 if outcome == "YANLIS" else 0
        b_cnt = 1 if outcome == "BOS" else 0
        s_cnt = 1 if outcome in ("SUPHELI_DOGRU", "SUPHELI", "SUSPECT") else 0
        if (w_cnt + b_cnt + s_cnt) == 0:
            continue

        reasons = [r.strip() for r in str(row["reason"] or "").split(",") if r.strip()]
        item_score = calculate_exam_mistake_score(
            wrong_count=w_cnt,
            blank_count=b_cnt,
            suspect_correct_count=s_cnt,
            reasons=reasons,
        )
        scores_by_tid[matched_tid] = round(
            scores_by_tid.get(matched_tid, 0.0) + item_score, 4
        )

    return scores_by_tid


def classify_topic(
    avg5: float,
    avg10: float,
    weak_threshold: float = 0.6,
    improving_drop_ratio: float = 0.7,
) -> str:
    """
    Avg5 ve Avg10 değerlerine göre konuyu sınıflandırır:
- Active Weakness: Son 5 denemede yüksek hata, önceki 10'luk pencerede düşük/orta.
- Improving Topic: Avg10 yüksek ama Avg5 belirgin şekilde azalmış.
- Persistent Weakness: Hem Avg5 hem Avg10 yüksek.
- Stable Topic: Düşük/stabil hata seviyesi.
    """
    high_avg5 = avg5 >= weak_threshold
    high_avg10 = avg10 >= weak_threshold

    if high_avg5 and high_avg10:
        if avg10 > 0 and avg5 <= avg10 * improving_drop_ratio:
            return "Improving Topic"
        return "Persistent Weakness"

    if high_avg5 and not high_avg10:
        return "Active Weakness"

    if high_avg10 and not high_avg5:
        return "Improving Topic"

    return "Stable Topic"


def analyze_topics_for_exam_type(
    exam_type: str,
    db_path: Path = DB_PATH,
    weak_threshold: float = 0.6,
) -> list[TopicAnalysisResult]:
    """
    Belirtilen sınav türü ('TYT' veya 'AYT') için son 10 deneme ve
    `practice_mistakes` (TEST / BRANŞ) kayıtlarına göre tüm konuların
    Avg5, Avg10, priority_score ve classification değerlerini döndürür.
    """
    if exam_type not in ("TYT", "AYT"):
        raise ValueError(f"Geçersiz sınav türü: {exam_type}")

    with get_connection(db_path) as conn:
        recent_exams = conn.execute(
            """
            SELECT id
            FROM exams
            WHERE exam_type = ?
            ORDER BY exam_date DESC, id DESC
            LIMIT 10;
            """,
            (exam_type,),
        ).fetchall()

        exam_ids = [int(row["id"]) for row in recent_exams]
        top5_ids = set(exam_ids[:5])
        top10_ids = set(exam_ids[:10])

        topic_cols = {r[1] for r in conn.execute("PRAGMA table_info(topics);").fetchall()}
        has_topic_code = "topic_code" in topic_cols

        if has_topic_code:
            topics = conn.execute(
                """
                SELECT id, topic_code, exam_type, subject, topic_name, weight
                FROM topics
                WHERE exam_type = ?;
                """,
                (exam_type,),
            ).fetchall()
        else:
            topics = conn.execute(
                """
                SELECT id, NULL AS topic_code, exam_type, subject, topic_name, weight
                FROM topics
                WHERE exam_type = ?;
                """,
                (exam_type,),
            ).fetchall()

        valid_topic_keys: dict[str, str] = {}
        for t in topics:
            tid_str = str(t["id"]).strip()
            valid_topic_keys[tid_str] = tid_str
            valid_topic_keys[tid_str.lower()] = tid_str
            if has_topic_code and t["topic_code"]:
                tcode_str = str(t["topic_code"]).strip()
                valid_topic_keys[tcode_str] = tid_str
                valid_topic_keys[tcode_str.lower()] = tid_str

        practice_scores_by_tid = _get_practice_topic_scores(
            conn=conn,
            valid_topic_keys=valid_topic_keys,
        )

        # exam_id -> topic_id -> puan sözlüğü
        scores_by_exam_topic: dict[int, dict[str, float]] = {}

        if exam_ids:
            placeholders = ",".join("?" for _ in exam_ids)
            mistake_rows = conn.execute(
                f"""
                SELECT
                    em.id AS mistake_id,
                    em.exam_id,
                    em.topic_id,
                    em.wrong_count,
                    em.blank_count,
                    em.suspect_correct_count,
                    GROUP_CONCAT(mr.reason, ',') AS reasons_csv
                FROM exam_mistakes em
                LEFT JOIN mistake_reasons mr ON mr.exam_mistake_id = em.id
                WHERE em.exam_id IN ({placeholders})
                GROUP BY em.id;
                """,
                exam_ids,
            ).fetchall()

            for row in mistake_rows:
                eid = int(row["exam_id"])
                tid = str(row["topic_id"])
                reasons = row["reasons_csv"].split(",") if row["reasons_csv"] else []
                score = calculate_exam_mistake_score(
                    wrong_count=int(row["wrong_count"]),
                    blank_count=int(row["blank_count"]),
                    suspect_correct_count=int(row["suspect_correct_count"]),
                    reasons=reasons,
                )
                scores_by_exam_topic.setdefault(eid, {})[tid] = score

    results: list[TopicAnalysisResult] = []

    for topic in topics:
        tid = str(topic["id"])
        weight = float(topic["weight"])
        practice_extra = float(practice_scores_by_tid.get(tid, 0.0))

        sum_5 = (
            sum(scores_by_exam_topic.get(eid, {}).get(tid, 0.0) for eid in top5_ids)
            + practice_extra
        )
        sum_10 = (
            sum(scores_by_exam_topic.get(eid, {}).get(tid, 0.0) for eid in top10_ids)
            + practice_extra
        )

        # SPEC 5.1: AvgN = Sum(ExamScore) / N (pencere boyutu 5 ve 10)
        avg5 = round(sum_5 / 5.0, 4)
        avg10 = round(sum_10 / 10.0, 4)

        classification = classify_topic(avg5=avg5, avg10=avg10, weak_threshold=weak_threshold)

        # Öncelik skoru: Avg5 ağırlıklı + Avg10 destekli + konu ağırlığı (weight)
        raw_priority = (avg5 * 0.75) + (avg10 * 0.25)
        priority_score = round(raw_priority * weight, 4)

        results.append(
            TopicAnalysisResult(
                topic_id=tid,
                exam_type=str(topic["exam_type"]),
                subject=str(topic["subject"]),
                topic_name=str(topic["topic_name"]),
                weight=weight,
                avg5=avg5,
                avg10=avg10,
                priority_score=priority_score,
                classification=classification,
            )
        )

    results.sort(key=lambda item: (-item.priority_score, -item.avg5, item.topic_name))
    return results