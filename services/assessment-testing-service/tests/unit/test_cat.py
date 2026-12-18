from math import isfinite
from uuid import uuid4

import pytest

from assessment_testing_service.application.attempts import AttemptError, grade
from assessment_testing_service.domain.cat import Item, Policy, decide, estimate


def test_information_and_probability():
    item = Item(uuid4(), uuid4(), 2, -1)
    assert item.probability(-1) == 0.5
    assert item.information(-1) == 1
    assert item.probability(-1000) == 0
    assert item.probability(1000) == 1
    assert estimate([(item, True), (item, False)]) is not None


@pytest.mark.parametrize("a,b", [(0, 1), (-1, 2), (float("nan"), 0), (1, float("inf"))])
def test_invalid_parameters(a, b):
    with pytest.raises(ValueError):
        Item(uuid4(), uuid4(), a, b)


def test_estimation_is_symmetric_and_finite():
    item = Item(uuid4(), uuid4(), 1, 0)
    assert estimate([]) is None
    assert estimate([(item, True), (item, False)]) == pytest.approx((0, 2**0.5))
    high, se = estimate([(item, True)] * 10)
    low, other_se = estimate([(item, False)] * 10)
    assert high > 0 and high == pytest.approx(-low)
    assert isfinite(se) and se == pytest.approx(other_se)


def test_different_answers_lead_to_different_items():
    topic = uuid4()
    mid, easy, hard = [Item(uuid4(), topic, 1, b) for b in (0, -1, 1)]
    bank = [mid, easy, hard]
    assert decide(bank, {}, Policy()).next_id == mid.id
    assert decide(bank, {mid.id: True}, Policy()).next_id == hard.id
    assert decide(bank, {mid.id: False}, Policy()).next_id == easy.id
    assert decide(bank, {mid.id: None}, Policy()).next_id == easy.id
    result = decide(bank, {item.id: None for item in bank}, Policy())
    assert result.reason == "exhausted" and result.theta is result.se is result.passed is None


def test_coverage_precision_and_limit():
    topic = uuid4()
    a, b = [Item(uuid4(), topic, 1, 0) for _ in range(2)]
    c = Item(uuid4(), uuid4(), 1, 3)
    policy = Policy(min_answers=1, max_items=3, target_se=3)
    assert decide([a, b, c], {a.id: True}, policy).next_id == c.id
    assert decide([a, b], {a.id: True}, policy).reason == "precision"
    assert decide([a, b], {a.id: True}, Policy(1, 1, pass_theta=0)).passed is None
    assert decide([a, b], {a.id: True}, Policy(1, 1)).reason == "limit"
    assert decide([a, b], {}, policy, expired=True).reason == "expired"


@pytest.mark.parametrize("correct", [True, False])
def test_confident_classification(correct):
    topic = uuid4()
    bank = [Item(uuid4(), topic, 1, 0) for _ in range(25)]
    result = decide(bank, {i.id: correct for i in bank}, Policy(pass_theta=0))
    assert result.reason == "confidence" and result.passed is correct


def test_grading():
    assert grade("multiple", ["A", "B"], ["B", "A"], ["A", "B"])
    assert grade("single", ["A", "B"], "A", "B") is False
    assert grade("open", [], "Да", " да ")
    for answer in (["A", "A"], ["Z"], [], "A"):
        with pytest.raises(AttemptError):
            grade("multiple", ["A", "B"], ["A"], answer)
