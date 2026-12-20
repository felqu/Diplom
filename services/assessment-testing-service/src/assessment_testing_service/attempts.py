"""Одна транзакция на старт или ответ. Строка попытки сериализует запросы."""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, contains_eager

from .cat import Item, Policy, decide
from .models import Assignment, Attempt, AttemptItem, QuestionVersion, TestItem


class AttemptError(Exception):
    def __init__(self, message, status=409):
        self.status = status
        super().__init__(message)


@dataclass(frozen=True)
class Submission:
    position: int
    response: str | list[str] | None


def grade(kind, options, key, value):
    if kind == "open":
        if not isinstance(value, str) or not value.strip():
            raise AttemptError("Ожидается текст ответа", 422)
        return value.strip().casefold() == key.strip().casefold()
    if kind == "single":
        if not isinstance(value, str) or value not in options:
            raise AttemptError("Выберите один из вариантов", 422)
        return value == key
    if (
        not isinstance(value, list)
        or not value
        or len(set(value)) != len(value)
        or not set(value) <= set(options)
    ):
        raise AttemptError("Ожидается список разных вариантов из задания", 422)
    return set(value) == set(key)


def start(db: Session, employee: UUID, assignment: UUID, number: int, policy: Policy):
    assigned = db.scalar(
        select(Assignment)
        .where(Assignment.id == assignment, Assignment.employee_id == employee)
        .with_for_update()
    )
    if assigned is None:
        raise AttemptError("Назначение не найдено", 404)
    previous = db.scalar(
        select(Attempt)
        .where(Attempt.assignment_id == assignment)
        .order_by(Attempt.attempt_no.desc())
        .limit(1)
    )
    if previous and previous.attempt_no == number:
        return advance(db, employee, previous.id, policy)
    if previous and previous.status == "in_progress":
        raise AttemptError("Сначала возобновите предыдущую попытку")
    if number != (previous.attempt_no + 1 if previous else 1) or number > assigned.max_attempts:
        raise AttemptError("Недопустимый номер попытки")

    now = db.scalar(select(func.clock_timestamp()))
    if not assigned.available_from <= now < assigned.deadline:
        raise AttemptError("Тест недоступен в данный момент")
    attempt = Attempt(
        assignment=assigned, attempt_no=number, started_at=now, cat_policy=asdict(policy)
    )
    db.add(attempt)
    db.flush()
    return advance(db, employee, attempt.id, policy)


def record_answer(current: AttemptItem, response: str | list[str] | None, now: datetime):
    if response is None:
        current.status = "skipped"
        return

    question = current.item.question
    current.is_correct = grade(
        question.question_type, question.options, question.answer_key, response
    )
    current.response = response
    current.status = "answered"
    current.answered_at = now


def capped_items(db: Session, version: UUID) -> set[UUID]:
    # Блокируем в одном порядке. Следующий запрос видит показы, которые
    # другие транзакции успели зафиксировать за время ожидания блокировки.
    limited = select(TestItem.id).where(
        TestItem.test_version_id == version, TestItem.max_presentations.is_not(None)
    )
    db.scalars(limited.order_by(TestItem.position).with_for_update(key_share=True)).all()
    count = (
        select(func.count())
        .select_from(AttemptItem)
        .where(AttemptItem.test_item_id == TestItem.id)
        .scalar_subquery()
    )
    return set(db.scalars(limited.where(count >= TestItem.max_presentations)))


def next_question(db: Session, attempt: Attempt, now: datetime, expired: bool):
    rows = db.execute(
        select(
            TestItem.id,
            TestItem.max_presentations,
            QuestionVersion.topic_id,
            QuestionVersion.irt_a,
            QuestionVersion.irt_b,
        )
        .join(TestItem.question)
        .where(TestItem.test_version_id == attempt.test_version_id)
        .order_by(TestItem.position)
    ).all()
    bank = [Item(r.id, r.topic_id, r.irt_a, r.irt_b) for r in rows]
    history = {item.test_item_id: item.is_correct for item in attempt.items}
    unavailable = set()
    if not expired and any(r.max_presentations for r in rows):
        unavailable = capped_items(db, attempt.test_version_id)

    decision = decide(
        bank, history, Policy(**attempt.cat_policy), expired=expired, unavailable=unavailable
    )
    attempt.theta = decision.theta
    attempt.theta_se = decision.se
    if decision.reason:
        attempt.status = "expired" if expired else "completed"
        attempt.finished_at = now
        attempt.reason = decision.reason
        attempt.passed = decision.passed
        attempt.requirements_met = decision.requirements_met
        return None

    current = AttemptItem(
        position=len(history) + 1, test_item_id=decision.next_id, presented_at=now
    )
    attempt.items.append(current)
    db.flush()
    return current


def advance(
    db: Session,
    employee: UUID,
    attempt: UUID,
    policy: Policy,
    submission: Submission | None = None,
):
    state = db.scalar(
        select(Attempt)
        .join(Attempt.assignment)
        .options(contains_eager(Attempt.assignment))
        .where(Attempt.id == attempt, Assignment.employee_id == employee)
        .with_for_update(of=Attempt)
        .execution_options(populate_existing=True)
    )
    if state is None:
        raise AttemptError("Попытка не найдена", 404)

    deadline = state.assignment.deadline
    if minutes := state.assignment.time_limit_minutes:
        deadline = min(deadline, state.started_at + timedelta(minutes=minutes))

    current = next((i for i in state.items if i.status == "presented"), None)
    if submission:
        saved = next((i for i in state.items if i.position == submission.position), None)
        if saved is None or (saved is not current and submission.response != saved.response):
            raise AttemptError("Позиция не предъявлена или ответ уже зафиксирован")
        if saved is not current:
            submission = None  # повтор запроса после потери соединения

    if state.status == "in_progress":
        if state.cat_policy is None:  # попытка началась до миграции 002
            state.cat_policy = asdict(policy)
        now = db.scalar(select(func.clock_timestamp()))
        expired = now >= deadline
        if current and (submission or expired):
            record_answer(current, None if expired else submission.response, now)
            current = None
        if current is None:
            current = next_question(db, state, now, expired)

    result = {"attempt_id": attempt, "deadline": deadline, "status": state.status}
    if current is None:
        return result | {
            "theta": state.theta,
            "theta_se": state.theta_se,
            "passed": state.passed,
            "reason": state.reason,
            "requirements_met": state.requirements_met,
        }

    question = current.item.question
    return result | {
        "position": current.position,
        "question": {
            "content": question.content,
            "question_type": question.question_type,
            "options": question.options,
        },
    }
