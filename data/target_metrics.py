# Dosya: target_metrics.py
from dataclasses import dataclass


@dataclass(frozen=True)
class AvgDistanceResult:
  diff_avg5: float
  diff_avg10: float
  text_avg5: str
  text_avg10: str


def compute_avg_distances(
    target_puan: float, avg5: float, avg10: float
) -> AvgDistanceResult:
  diff5 = round(avg5 - target_puan, 5)
  diff10 = round(avg10 - target_puan, 5)

  if diff5 >= 0:
    text5 = f"+{diff5:.2f} puan (Avg5 üstünde)"
  else:
    text5 = f"{abs(diff5):.2f} puan uzak (Avg5)"

  if diff10 >= 0:
    text10 = f"+{diff10:.2f} puan (Avg10 üstünde)"
  else:
    text10 = f"{abs(diff10):.2f} puan uzak (Avg10)"

  return AvgDistanceResult(
      diff_avg5=diff5,
      diff_avg10=diff10,
      text_avg5=text5,
      text_avg10=text10,
  )