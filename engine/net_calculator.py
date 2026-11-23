from config import AYT_QUESTION_COUNTS, TYT_QUESTION_COUNTS


def calculate_subject_net(
    correct: int,
    wrong: int,
    question_count: int,
    subject_label: str = "Subject",
) -> dict[str, int | float]:
    """Tek bir ders için boş sayısını ve neti doğrular ve hesaplar."""
    if question_count <= 0:
        raise ValueError(f"{subject_label} için soru sayısı pozitif olmalıdır.")
    if correct < 0 or wrong < 0:
        raise ValueError(f"{subject_label} için doğru ve yanlış sayısı negatif olamaz.")
    if correct + wrong > question_count:
        raise ValueError(
            f"{subject_label} için doğru ({correct}) + yanlış ({wrong}) toplamı "
            f"soru sayısını ({question_count}) aşamaz."
        )

    blank = question_count - correct - wrong
    net = round(correct - (wrong / 4.0), 4)

    return {
        "correct": correct,
        "wrong": wrong,
        "blank": blank,
        "net": net,
    }


def calculate_tyt_nets(answers_by_subject: dict[str, tuple[int, int]]) -> dict[str, float]:
    """
    TYT ders sözlüğü bekler:
    {'turkce': (correct, wrong), 'sosyal': (c, w), 'matematik': (c, w), 'fen': (c, w)}
    """
    nets: dict[str, float] = {}
    total_net = 0.0

    for subject, max_q in TYT_QUESTION_COUNTS.items():
        if subject not in answers_by_subject:
            raise ValueError(f"Eksik TYT dersi: {subject}")
        correct, wrong = answers_by_subject[subject]
        result = calculate_subject_net(correct, wrong, max_q, subject_label=f"TYT {subject}")
        net_val = float(result["net"])
        nets[f"net_{subject}"] = net_val
        total_net += net_val

    nets["total_net"] = round(total_net, 4)
    return nets


def calculate_ayt_nets(answers_by_subject: dict[str, tuple[int, int]]) -> dict[str, float]:
    """
    AYT ders sözlüğü bekler:
    {'ayt_mat': (correct, wrong), 'ayt_fen': (correct, wrong)}
    """
    nets: dict[str, float] = {}
    total_net = 0.0

    for subject, max_q in AYT_QUESTION_COUNTS.items():
        if subject not in answers_by_subject:
            raise ValueError(f"Eksik AYT dersi: {subject}")
        correct, wrong = answers_by_subject[subject]
        result = calculate_subject_net(correct, wrong, max_q, subject_label=f"AYT {subject}")
        net_val = float(result["net"])
        nets[f"net_{subject}"] = net_val
        total_net += net_val

    nets["total_net"] = round(total_net, 4)
    return nets