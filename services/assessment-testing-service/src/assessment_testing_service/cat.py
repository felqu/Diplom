"""Поэлементный CAT. Все задания одной попытки должны иметь общую шкалу 2PL."""

from dataclasses import dataclass
from math import exp, fsum, isfinite, log1p, sqrt
from uuid import UUID


@dataclass(frozen=True)
class Item:
    id: UUID
    topic: UUID
    a: float
    b: float

    def __post_init__(self):
        if not (isfinite(self.a) and self.a > 0 and isfinite(self.b)):
            raise ValueError("Для 2PL требуются конечные a > 0 и b")

    def probability(self, theta: float) -> float:
        z = self.a * (theta - self.b)
        t = exp(-abs(z))
        return 1 / (1 + t) if z >= 0 else t / (1 + t)

    def information(self, theta: float) -> float:
        t = exp(-abs(self.a * (theta - self.b)))
        return (self.a * t) * self.a / (1 + t) ** 2


@dataclass(frozen=True)
class Policy:
    min_answers: int = 5
    max_items: int = 30
    target_se: float = 0.35
    pass_theta: float | None = None

    def __post_init__(self):
        if not (1 <= self.min_answers <= self.max_items and 0 < self.target_se < float("inf")):
            raise ValueError("Проверьте лимиты CAT и целевую ошибку")
        if self.pass_theta is not None and not isfinite(self.pass_theta):
            raise ValueError("Порог аттестации должен быть конечным")


@dataclass(frozen=True)
class Decision:
    theta: float | None
    se: float | None
    passed: bool | None
    reason: str | None
    next_id: UUID | None
    requirements_met: bool


# Квадратура на сетке [-8, 8] с шагом 0.05. Общие множители плотности
# N(0, 1) и шаг сетки сокращаются при нормировке.
GRID = tuple(i / 20 for i in range(-160, 161))


def estimate(answers: list[tuple[Item, bool]]) -> tuple[float, float]:
    """EAP и стандартное отклонение по N(0, 1) и всей истории ответов."""
    if not answers:
        return 0.0, 1.0

    log_weights = [-0.5 * theta**2 for theta in GRID]
    for item, correct in answers:
        slope = item.a if correct else -item.a
        for k, theta in enumerate(GRID):
            z = slope * (theta - item.b)
            # log P для верного ответа или log(1 − P) для неверного.
            log_weights[k] += min(z, 0.0) - log1p(exp(-abs(z)))

    peak = max(log_weights)
    weights = [exp(w - peak) for w in log_weights]
    total = fsum(weights)
    mean = fsum(t * w for t, w in zip(GRID, weights)) / total
    variance = fsum((t - mean) ** 2 * w for t, w in zip(GRID, weights)) / total
    return mean, sqrt(variance)


def decide(
    bank: list[Item],
    history: dict[UUID, bool | None],
    policy: Policy,
    *,
    expired: bool = False,
    unavailable: set[UUID] | None = None,
) -> Decision:
    """В банк входят все темы версии, включая задания с исчерпанным лимитом показов."""
    answers = [(i, history[i.id]) for i in bank if history.get(i.id) is not None]
    theta, se = estimate(answers)
    uncovered = {i.topic for i in bank} - {i.topic for i, _ in answers}
    ready = len(answers) >= policy.min_answers and not uncovered
    requirements_met = ready and se <= policy.target_se

    passed = None
    if ready and policy.pass_theta is not None:
        if theta - 1.96 * se >= policy.pass_theta:
            passed = True
        elif theta + 1.96 * se < policy.pass_theta:
            passed = False

    if expired:
        reason = "expired"
    elif passed is not None:
        reason = "confidence"
    elif requirements_met and policy.pass_theta is None:
        reason = "precision"
    elif len(history) >= policy.max_items:
        reason = "limit"
    else:
        excluded = history.keys() | (unavailable or set())
        remaining = [i for i in bank if i.id not in excluded]
        candidates = [i for i in remaining if i.topic in uncovered] or remaining
        if candidates:
            # При равной информации сохраняем порядок опубликованного банка.
            best = max(candidates, key=lambda i: i.information(theta))
            return Decision(theta, se, None, None, best.id, requirements_met)
        reason = "exhausted"

    # Без ответов априорное распределение не выдаём за результат измерения.
    if not answers:
        return Decision(None, None, None, reason, None, False)
    return Decision(theta, se, passed, reason, None, requirements_met)
