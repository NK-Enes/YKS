# Dosya: engine/hunter_rank_engine.py
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from config import DB_PATH
from db.database import get_connection
from engine.hunter_status_sync import apply_xp_delta, sync_and_get_hunter_status


@dataclass(frozen=True)
class HunterRankTier:
    rank_code: str
    title: str
    min_xp: float
    max_xp: float
    required_tyt_net: float
    required_ayt_net: float


HUNTER_TIERS: tuple[HunterRankTier, ...] = (
    HunterRankTier("E", "RÜTBE E", 0.0, 100.0, 35.0, 0.0),
    HunterRankTier("D", "RÜTBE D", 100.0, 240.0, 50.0, 15.0),
    HunterRankTier("C", "RÜTBE C", 240.0, 420.0, 60.0, 30.0),
    HunterRankTier("B", "RÜTBE B", 420.0, 650.0, 72.0, 45.0),
    HunterRankTier("A", "RÜTBE A", 650.0, 920.0, 82.0, 58.0),
    HunterRankTier("S", "RÜTBE S", 920.0, 999999.0, 92.0, 68.0),
)


@dataclass(frozen=True)
class HunterRankViewState:
    current_tier: HunterRankTier
    next_tier: HunterRankTier | None
    total_xp: float
    bar_ratio: float
    current_tyt_net: float
    current_ayt_net: float
    required_tyt_net: float
    required_ayt_net: float
    net_condition_met: bool
    bar_condition_met: bool
    unlocked: bool
    recent_study_entries: list[str]


def ensure_study_logs_table(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS study_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            minutes INTEGER NOT NULL,
            subject TEXT NOT NULL,
            note TEXT NOT NULL,
            xp_earned REAL NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()


def add_custom_study_log(
    minutes: int,
    subject: str,
    note: str = "",
    db_path: Path = DB_PATH,
) -> float:
    """
    Öğrencinin girdiği çalışmayı kaydeder ve kazanılan XP'yi `hunter_status`
    tablosuna işler. Kural: 1 saat (60 dk) = 1 XP.
    """
    safe_minutes = max(1, int(minutes))
    clean_subject = (subject or "GENEL").strip().upper()
    clean_note = (note or f"{safe_minutes} dk {clean_subject} çalışıldı").strip()
    xp_earned = round(safe_minutes / 60.0, 2)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    with get_connection(db_path) as conn:
        ensure_study_logs_table(conn)
        conn.execute(
            """
            INSERT INTO study_logs (minutes, subject, note, xp_earned, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (safe_minutes, clean_subject, clean_note, xp_earned, now_str),
        )
        conn.commit()

    if xp_earned > 0:
        apply_xp_delta(xp_earned, db_path=db_path)

    return xp_earned


def _get_latest_tyt_and_ayt_nets(db_path: Path = DB_PATH) -> tuple[float, float]:
    """exams tablosundan en güncel TYT net ve AYT net değerlerini döner."""
    with get_connection(db_path) as conn:
        tyt_row = conn.execute(
            """
            SELECT total_net
            FROM exams
            WHERE exam_type = 'TYT'
            ORDER BY exam_date DESC, id DESC
            LIMIT 1;
            """
        ).fetchone()

        ayt_row = conn.execute(
            """
            SELECT total_net
            FROM exams
            WHERE exam_type = 'AYT'
            ORDER BY exam_date DESC, id DESC
            LIMIT 1;
            """
        ).fetchone()

    tyt_net = (
        float(tyt_row["total_net"])
        if tyt_row and tyt_row["total_net"] is not None
        else 0.0
    )
    ayt_net = (
        float(ayt_row["total_net"])
        if ayt_row and ayt_row["total_net"] is not None
        else 0.0
    )
    return round(tyt_net, 2), round(ayt_net, 2)


def _get_quest_and_study_xp(
    db_path: Path = DB_PATH,
) -> tuple[float, list[str]]:
    """Günlük görevler + çalışma girdilerinden yedek XP ve son çalışma listesini döner."""
    quest_xp = 0.0
    study_xp = 0.0
    recent_logs: list[str] = []

    with get_connection(db_path) as conn:
        quest_table = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='quests'"
        ).fetchone()
        if quest_table:
            cols = [
                r[1] for r in conn.execute("PRAGMA table_info(quests)").fetchall()
            ]
            if "is_completed" in cols and "xp_reward" in cols:
                row = conn.execute(
                    "SELECT COALESCE(SUM(xp_reward), 0) FROM quests WHERE is_completed = 1"
                ).fetchone()
                quest_xp = float(row[0] or 0.0)
            elif "completed" in cols and "xp" in cols:
                row = conn.execute(
                    "SELECT COALESCE(SUM(xp), 0) FROM quests WHERE completed = 1"
                ).fetchone()
                quest_xp = float(row[0] or 0.0)

        ensure_study_logs_table(conn)
        s_row = conn.execute(
            "SELECT COALESCE(SUM(xp_earned), 0) FROM study_logs"
        ).fetchone()
        study_xp = float(s_row[0] or 0.0)

        log_rows = conn.execute(
            """
            SELECT minutes, subject, note, xp_earned, created_at
            FROM study_logs
            ORDER BY id DESC
            LIMIT 6
            """
        ).fetchall()

        for r in log_rows:
            recent_logs.append(
                f"• {r['minutes']} dk [{r['subject']}] — {r['note']}"
                f" (+{float(r['xp_earned']):.2f} XP)"
            )

    return round(quest_xp + study_xp, 2), recent_logs


def _get_synced_xp_and_rank(db_path: Path) -> tuple[float, str | None, list[str]]:
    """
    `hunter_status` tablosundaki güncel XP ve rank değerini döner;
    çalışma geçmiş satırlarını `_get_quest_and_study_xp` üzerinden alır.
    """
    fallback_xp, recent_logs = _get_quest_and_study_xp(db_path=db_path)
    try:
        status = sync_and_get_hunter_status(db_path=db_path)
        db_xp = float(status.get("total_xp", fallback_xp))
        db_rank = str(status.get("rank") or "").strip().upper() or None
        return db_xp, db_rank, recent_logs
    except Exception:
        return fallback_xp, None, recent_logs


def evaluate_hunter_rank_view(db_path: Path = DB_PATH) -> HunterRankViewState:
    total_xp, db_rank, recent_logs = _get_synced_xp_and_rank(db_path=db_path)
    current_tyt_net, current_ayt_net = _get_latest_tyt_and_ayt_nets(db_path=db_path)

    current_idx = 0
    for idx in range(1, len(HUNTER_TIERS)):
        prev_tier = HUNTER_TIERS[idx - 1]
        target_tier = HUNTER_TIERS[idx]
        bar_ok = total_xp >= prev_tier.max_xp
        nets_ok = (current_tyt_net >= target_tier.required_tyt_net) and (
            current_ayt_net >= target_tier.required_ayt_net
        )
        if bar_ok and nets_ok:
            current_idx = idx
        else:
            break

    if db_rank:
        for idx, tier in enumerate(HUNTER_TIERS):
            if tier.rank_code.upper() == db_rank:
                current_idx = idx
                break

    current_tier = HUNTER_TIERS[current_idx]
    next_tier = (
        HUNTER_TIERS[current_idx + 1]
        if current_idx + 1 < len(HUNTER_TIERS)
        else None
    )

    if next_tier is None:
        return HunterRankViewState(
            current_tier=current_tier,
            next_tier=None,
            total_xp=total_xp,
            bar_ratio=1.0,
            current_tyt_net=current_tyt_net,
            current_ayt_net=current_ayt_net,
            required_tyt_net=current_tier.required_tyt_net,
            required_ayt_net=current_tier.required_ayt_net,
            net_condition_met=True,
            bar_condition_met=True,
            unlocked=True,
            recent_study_entries=recent_logs,
        )

    span = max(1.0, current_tier.max_xp - current_tier.min_xp)
    bar_ratio = max(0.0, min(1.0, (total_xp - current_tier.min_xp) / span))
    bar_met = total_xp >= current_tier.max_xp
    net_met = (current_tyt_net >= next_tier.required_tyt_net) and (
        current_ayt_net >= next_tier.required_ayt_net
    )

    unlocked = net_met or (bar_met and net_met)

    return HunterRankViewState(
        current_tier=current_tier,
        next_tier=next_tier,
        total_xp=total_xp,
        bar_ratio=bar_ratio,
        current_tyt_net=current_tyt_net,
        current_ayt_net=current_ayt_net,
        required_tyt_net=next_tier.required_tyt_net,
        required_ayt_net=next_tier.required_ayt_net,
        net_condition_met=net_met,
        bar_condition_met=bar_met,
        unlocked=unlocked,
        recent_study_entries=recent_logs,
    )