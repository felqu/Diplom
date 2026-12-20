"""Одна транзакция на старт или ответ. Строка попытки сериализует запросы."""

from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb

from ..domain.cat import Item, Policy, decide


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


def start(db: Connection, employee: UUID, assignment: UUID, number: int, policy: Policy):
    row = db.execute(
        """
        SELECT * FROM assignments WHERE id = %s AND employee_id = %s FOR UPDATE
    """,
        (assignment, employee),
    ).fetchone()
    if not row:
        raise AttemptError("Назначение не найдено", 404)
    previous = db.execute(
        """
        SELECT id, attempt_no, status FROM attempts WHERE assignment_id = %s
        ORDER BY attempt_no DESC LIMIT 1
    """,
        (assignment,),
    ).fetchone()
    if previous and previous["attempt_no"] == number:
        return advance(db, employee, previous["id"], policy)
    if previous and previous["status"] == "in_progress":
        raise AttemptError("Сначала возобновите предыдущую попытку")
    if number != (previous["attempt_no"] + 1 if previous else 1) or number > row["max_attempts"]:
        raise AttemptError("Недопустимый номер попытки")
    now = db.execute("SELECT clock_timestamp() AS t").fetchone()["t"]
    if not row["available_from"] <= now < row["deadline"]:
        raise AttemptError("Тест недоступен в данный момент")
    attempt = db.execute(
        """
        INSERT INTO attempts (assignment_id, test_version_id, attempt_no, started_at)
        VALUES (%s, %s, %s, %s) RETURNING id
    """,
        (assignment, row["test_version_id"], number, now),
    ).fetchone()
    return advance(db, employee, attempt["id"], policy)


def advance(
    db: Connection,
    employee: UUID,
    attempt: UUID,
    policy: Policy,
    submission: Submission | None = None,
):
    row = db.execute(
        """
        SELECT a.*, s.deadline, s.time_limit_minutes FROM attempts a
        JOIN assignments s ON s.id = a.assignment_id
        WHERE a.id = %s AND s.employee_id = %s FOR UPDATE OF a
    """,
        (attempt, employee),
    ).fetchone()
    if not row:
        raise AttemptError("Попытка не найдена", 404)

    deadline = row["deadline"]
    if row["time_limit_minutes"]:
        deadline = min(deadline, row["started_at"] + timedelta(minutes=row["time_limit_minutes"]))
    now = db.execute("SELECT clock_timestamp() AS t").fetchone()["t"]
    expired = now >= deadline
    version = row["test_version_id"]
    records = db.execute(
        """
        SELECT i.id, q.topic_id, q.irt_a, q.irt_b, a.position, a.status, a.is_correct, a.response
        FROM test_items i JOIN question_versions q ON q.id = i.question_version_id
        LEFT JOIN attempt_items a ON a.test_item_id = i.id AND a.attempt_id = %s
        WHERE i.test_version_id = %s ORDER BY i.position
    """,
        (attempt, version),
    ).fetchall()
    bank = [Item(r["id"], r["topic_id"], r["irt_a"], r["irt_b"]) for r in records]
    history = {r["id"]: r["is_correct"] for r in records if r["status"] in ("skipped", "answered")}
    current = next((r for r in records if r["status"] == "presented"), None)
    if submission:
        saved = next((r for r in records if r["position"] == submission.position), None)
        if not saved or (saved != current and submission.response != saved["response"]):
            raise AttemptError("Позиция не предъявлена или ответ уже зафиксирован")
        if saved != current:
            submission = None  # повтор запроса после потери соединения

    result = {"attempt_id": attempt, "deadline": deadline}
    if row["status"] != "in_progress":
        return result | {k: row[k] for k in ("status", "theta", "theta_se", "passed")}

    if current and (submission or expired):
        response = None if expired else submission.response
        correct = None
        if response is not None:
            question = db.execute(
                """
                SELECT q.question_type, q.options, q.answer_key FROM question_versions q
                JOIN test_items i ON i.question_version_id = q.id WHERE i.id = %s
            """,
                (current["id"],),
            ).fetchone()
            correct = grade(
                question["question_type"], question["options"], question["answer_key"], response
            )
        db.execute(
            """
            UPDATE attempt_items SET status = %s, response = %s, is_correct = %s, answered_at = %s
            WHERE attempt_id = %s AND position = %s
        """,
            (
                "skipped" if response is None else "answered",
                None if response is None else Jsonb(response),
                correct,
                None if response is None else now,
                attempt,
                current["position"],
            ),
        )
        history[current["id"]] = correct
        current = None

    if current is None:
        decision = decide(bank, history, policy, expired=expired)
        if decision.reason:
            status = "expired" if expired else "completed"
            db.execute(
                """
                UPDATE attempts SET status = %s, finished_at = %s, theta = %s, theta_se = %s,
                                    passed = %s WHERE id = %s
            """,
                (status, now, decision.theta, decision.se, decision.passed, attempt),
            )
            return result | {
                "status": status,
                "theta": decision.theta,
                "theta_se": decision.se,
                "passed": decision.passed,
                "reason": decision.reason,
            }
        current = {"id": decision.next_id, "position": len(history) + 1}
        db.execute(
            """
            INSERT INTO attempt_items (attempt_id, position, test_item_id, test_version_id, presented_at)
            VALUES (%s, %s, %s, %s, %s)
        """,
            (attempt, current["position"], current["id"], version, now),
        )
    question = db.execute(
        """
        SELECT q.content, q.question_type, q.options FROM presented_questions q
        JOIN test_items i ON i.question_version_id = q.id WHERE i.id = %s
    """,
        (current["id"],),
    ).fetchone()
    return result | {"status": "in_progress", "position": current["position"], "question": question}
