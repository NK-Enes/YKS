# Dosya: engine/review_flow.py
from dataclasses import dataclass


@dataclass
class ReviewStep:
    step_index: int
    total_steps: int
    outcome_type: str  # "YANLIS" veya "BOS"
    item_order: int    # 1, 2, 3...
    subject: str       # Örn: "Türkçe", "Matematik"


def build_sequential_review_steps(
    subject: str, wrong_count: int, blank_count: int
) -> list[ReviewStep]:
  ordered: list[tuple[str, int]] = []
  for i in range(1, max(0, wrong_count) + 1):
    ordered.append(("YANLIS", i))
  for j in range(1, max(0, blank_count) + 1):
    ordered.append(("BOS", j))

  total = len(ordered)
  return [
      ReviewStep(
          step_index=idx + 1,
          total_steps=total,
          outcome_type=kind,
          item_order=order,
          subject=subject,
      )
      for idx, (kind, order) in enumerate(ordered)
  ]


def build_multi_subject_review_steps(
    subject_counts: list[tuple[str, int, int]],
) -> list[ReviewStep]:
  """
    subject_counts: [(subject, wrong_count, blank_count), ...]
    Her dersin yanlış ve boşlarını sırayla birleştirip tek bir adım listesi üretir.
    """
  all_steps: list[ReviewStep] = []
  for subj, wrong_cnt, blank_cnt in subject_counts:
    part_steps = build_sequential_review_steps(subj, wrong_cnt, blank_cnt)
    all_steps.extend(part_steps)

  total = len(all_steps)
  return [
      ReviewStep(
          step_index=idx + 1,
          total_steps=total,
          outcome_type=st.outcome_type,
          item_order=st.item_order,
          subject=st.subject,
      )
      for idx, st in enumerate(all_steps)
  ]

def build_multi_subject_review_steps(
    subject_counts: list[tuple[str, int, int]],
) -> list[ReviewStep]:
    all_steps: list[ReviewStep] = []
    for subj, wrong_cnt, blank_cnt in subject_counts:
        all_steps.extend(build_sequential_review_steps(subj, wrong_cnt, blank_cnt))

    total = len(all_steps)
    return [
        ReviewStep(
            step_index=idx + 1,
            total_steps=total,
            outcome_type=st.outcome_type,
            item_order=st.item_order,
            subject=st.subject,
        )
        for idx, st in enumerate(all_steps)
    ]


def calculate_session_stats(correct: int, wrong: int, blank: int) -> tuple[float, float]:
    c = max(0, int(correct))
    w = max(0, int(wrong))
    b = max(0, int(blank))
    total_q = c + w + b
    net = round(c - (w / 4.0), 2)
    accuracy = round((c / total_q) * 100.0, 2) if total_q > 0 else 0.0
    return net, accuracy