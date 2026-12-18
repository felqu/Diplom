"""Поэлементный CAT. Все задания одной попытки должны иметь общую шкалу 2PL."""

from dataclasses import dataclass
from math import exp, fsum, isfinite, sqrt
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


def estimate(answers: list[tuple[Item, bool]]) -> tuple[float, float] | None:
    """MAP с априорным N(0, 1). SE по информации заданий, без вклада априора."""
    if not answers:
        return None

    # Производная логарифма апостериорной плотности строго убывает.
    # При любом наборе ответов её корень лежит в [-sum(a), sum(a)].
    high = fsum(item.a for item, _ in answers)
    low = -high
    for _ in range(64):
        theta = (low + high) / 2
        score = fsum(item.a * (int(y) - item.probability(theta)) for item, y in answers)
        if score == theta:
            break
        if score > theta:
            low = theta
        else:
            high = theta
    info = fsum(item.information(theta) for item, _ in answers)
    if not isfinite(info) or info <= 0:
        return None
    return theta, 1 / sqrt(info)


def decide(
    bank: list[Item], history: dict[UUID, bool | None], policy: Policy, *, expired: bool = False
) -> Decision:
    """Порядок банка задаёт приоритет при равной информации. None означает пропуск."""
    answers = [(i, history[i.id]) for i in bank if history.get(i.id) is not None]
    theta, se = estimate(answers) or (None, None)
    remaining = [i for i in bank if i.id not in history]
    covered = {i.topic for i, _ in answers}
    uncovered = {i.topic for i in bank} - covered
    ready = len(answers) >= policy.min_answers and not uncovered and se is not None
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
    elif ready and se <= policy.target_se and policy.pass_theta is None:
        reason = "precision"
    elif len(history) >= policy.max_items:
        reason = "limit"
    elif not remaining:
        reason = "exhausted"
    else:
        candidates = [i for i in remaining if i.topic in uncovered] or remaining
        best = max(candidates, key=lambda i: i.information(theta or 0.0))
        return Decision(theta, se, None, None, best.id)
    return Decision(theta, se, passed, reason, None)
