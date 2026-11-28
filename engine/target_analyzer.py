from dataclasses import dataclass
from pathlib import Path

from config import DB_PATH
from db.database import get_connection


@dataclass(frozen=True)
class TargetComparisonResult:
    target_id: int
    exam_type: str
    program_name: str
    target_rank: int | None
    current_net: float
    target_net: float
    net_difference: float
    status: str  # "Safe" | "Borderline" | "Far"


def get_latest_net_for_exam_type(
    exam_type: str,
    db_path: Path = DB_PATH,
) -> float:
    """İlgili sınav türü ('TYT' veya 'AYT') için en son girilen denemenin netini döndürür."""
    if exam_type not in ("TYT", "AYT"):
        raise ValueError(f"Geçersiz sınav türü: {exam_type}")

    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT total_net
            FROM exams
            WHERE exam_type = ?
            ORDER BY exam_date DESC, id DESC
            LIMIT 1;
            """,
            (exam_type,),
        ).fetchone()

    return float(row["total_net"]) if row is not None else 0.0

def get_avg_nets_for_exam_type(
    exam_type: str,
    db_path: Path = DB_PATH,
) -> tuple[float, float]:
  """
    İlgili sınav türü ('TYT' veya 'AYT') için exams tablosundaki son 5 ve son 10
    denemenin total_net ortalamasını (avg5_net, avg10_net) döndürür.
    """
  if exam_type not in ("TYT", "AYT"):
    raise ValueError(f"Geçersiz sınav türü: {exam_type}")

  with get_connection(db_path) as conn:
    rows = conn.execute(
        """
            SELECT total_net
            FROM exams
            WHERE exam_type = ?
            ORDER BY exam_date DESC, id DESC
            LIMIT 10;
            """,
        (exam_type,),
    ).fetchall()

  nets = [float(r["total_net"]) for r in rows if r["total_net"] is not None]
  if not nets:
    return 0.0, 0.0

  last_5 = nets[:5]
  avg5_net = round(sum(last_5) / len(last_5), 2)
  avg10_net = round(sum(nets) / len(nets), 2)
  return avg5_net, avg10_net


def determine_target_status(
    current_net: float,
    target_net: float,
    borderline_ratio: float = 0.10,
) -> str:
    """
    Mevcut net ile hedef net arasındaki ilişkiye göre durum etiketi döndürür:
    - Safe: current_net >= target_net
    - Borderline: hedef netin %10'u içinde (target_net * (1 - borderline_ratio) <= current_net < target_net)
    - Far: hedef netin %10'undan daha fazla geride
    """
    if target_net <= 0:
        return "Safe" if current_net >= target_net else "Far"

    if current_net >= target_net:
        return "Safe"

    threshold_net = target_net * (1.0 - borderline_ratio)
    if current_net >= threshold_net:
        return "Borderline"

    return "Far"


def analyze_targets(
    exam_type: str | None = None,
    current_net_overrides: dict[str, float] | None = None,
    borderline_ratio: float = 0.10,
    db_path: Path = DB_PATH,
) -> list[TargetComparisonResult]:
    """
    Kayıtlı hedefleri mevcut net performansıyla kıyaslar.
    Not: Bu değerler net bazlı göstergelerdir; kesin yerleştirme tahmini değildir.
    """
    overrides = current_net_overrides or {}
    latest_nets: dict[str, float] = {}

    for et in ("TYT", "AYT"):
        if et in overrides:
            latest_nets[et] = float(overrides[et])
        else:
            latest_nets[et] = get_latest_net_for_exam_type(et, db_path=db_path)

    targets = list_targets(exam_type=exam_type, db_path=db_path)
    results: list[TargetComparisonResult] = []

    for t in targets:
        et = str(t["exam_type"])
        current_net = latest_nets.get(et, 0.0)
        target_net = float(t["target_net"])
        diff = round(current_net - target_net, 4)
        status = determine_target_status(
            current_net=current_net,
            target_net=target_net,
            borderline_ratio=borderline_ratio,
        )

        results.append(
            TargetComparisonResult(
                target_id=int(t["id"]),
                exam_type=et,
                program_name=str(t["program_name"]),
                target_rank=int(t["target_rank"]) if t["target_rank"] is not None else None,
                current_net=round(current_net, 4),
                target_net=round(target_net, 4),
                net_difference=diff,
                status=status,
            )
        )

    return results