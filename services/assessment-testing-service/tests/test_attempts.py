"""Интеграционные тесты работают в изолированной схеме с откатом транзакции."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import cast, create_engine, delete, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema

from assessment_testing_service import main, models
from assessment_testing_service.attempts import AttemptError, Submission, advance, start
from assessment_testing_service.cat import Policy
from assessment_testing_service.database import database_url

pytestmark = pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Нужен PostgreSQL")


@pytest.fixture
def migrations():
    engine = create_engine(database_url(os.environ["TEST_DATABASE_URL"]))
    with engine.connect() as conn:
        schema = "cat_" + uuid4().hex
        conn.execute(CreateSchema(schema))
        conn.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        cfg = Config(Path(__file__).parents[1] / "alembic.ini")
        cfg.attributes["connection"] = conn
        yield cfg
    engine.dispose()


@pytest.fixture
def db(migrations):
    command.upgrade(migrations, "head")
    with Session(migrations.attributes["connection"]) as session:
        yield session


def seed(db, mixed=False, max_presentations=None):
    topic = models.Topic(name="Тема")
    version = models.TestVersion(test=models.Test(title="CAT"), version_no=1)
    for index, b in enumerate([0, -1, 1], start=1):
        question = models.QuestionVersion(
            question=models.Question(),
            version_no=1,
            topic=topic,
            question_type="single",
            content=f"b={b}",
            options=["А", "Б"],
            answer_key="А",
            irt_a=1,
            irt_b=b,
            calibration_version="other" if mixed and index == 3 else "v1",
        )
        db.add(
            models.TestItem(
                version=version,
                question=question,
                position=index,
                max_presentations=max_presentations,
            )
        )
    db.flush()
    version.status = "published"
    db.flush()
    assigned = models.Assignment(
        version=version,
        employee_id=uuid4(),
        assigned_by=uuid4(),
        deadline=datetime.now(UTC) + timedelta(days=1),
    )
    db.add(assigned)
    db.flush()
    return assigned.employee_id, assigned.id


def test_migrations(migrations):
    command.upgrade(migrations, "head")
    command.check(migrations)
    command.downgrade(migrations, "base")
    command.upgrade(migrations, "head")
    command.check(migrations)


@pytest.mark.parametrize("legacy_version", ["001", "002"])
def test_adopt_existing_schema(migrations, legacy_version):
    command.upgrade(migrations, legacy_version)
    conn = migrations.attributes["connection"]
    topic = uuid4()
    conn.execute(models.Topic.__table__.insert().values(id=topic, name="Тема"))
    # У старых томов нет таблицы alembic_version.
    conn.exec_driver_sql("DROP TABLE alembic_version")
    command.upgrade(migrations, "head")
    command.check(migrations)
    assert conn.scalar(select(models.Topic.name).where(models.Topic.id == topic)) == "Тема"


def test_attempt(db):
    user, assignment = seed(db)
    policy = Policy()
    first = start(db, user, assignment, 1, policy)
    assert first == start(db, user, assignment, 1, policy)
    assert first["question"]["content"] == "b=0"
    assert "answer_key" not in first["question"]
    attempt = first["attempt_id"]
    with pytest.raises(AttemptError):
        advance(db, uuid4(), attempt, policy)
    with pytest.raises(AttemptError):
        advance(db, user, attempt, policy, Submission(1, "В"))
    second = advance(db, user, attempt, policy, Submission(1, "А"))
    assert second["question"]["content"] == "b=1"
    assert second == advance(db, user, attempt, policy, Submission(1, "А"))
    with pytest.raises(AttemptError):
        advance(db, user, attempt, policy, Submission(1, "Б"))
    assert advance(db, user, attempt, policy, Submission(2, None))["position"] == 3
    final = advance(db, user, attempt, policy, Submission(3, "А"))
    assert final["theta"] > 0 and final["theta_se"] > 0 and final["passed"] is None
    assert final["reason"] == "exhausted"
    assert db.scalar(select(func.count()).select_from(models.AttemptItem)) == 3
    with pytest.raises(AttemptError):
        start(db, user, assignment, 2, policy)


def test_failed_request_rolls_back_answer_and_next_question(db, monkeypatch):
    user, assignment = seed(db)
    factory = sessionmaker(db.connection(), join_transaction_mode="create_savepoint")
    monkeypatch.setattr(main, "sessions", lambda: factory)
    first = main.transaction(start, user, assignment, 1, Policy())

    def interrupted(session):
        advance(session, user, first["attempt_id"], Policy(), Submission(1, "А"))
        session.flush()
        raise RuntimeError("Сбой после записи ответа")

    with pytest.raises(RuntimeError, match="Сбой после записи"):
        main.transaction(interrupted)
    assert main.transaction(start, user, assignment, 1, Policy()) == first
    assert db.scalar(select(func.count()).select_from(models.AttemptItem)) == 1


def test_estimates_and_policy_are_saved_for_resume(db):
    user, assignment = seed(db)
    first = start(db, user, assignment, 1, Policy(2, 2, 1.0))
    attempt = first["attempt_id"]
    state = db.get(models.Attempt, attempt)
    assert (state.theta, state.theta_se) == (0, 1)

    advance(db, user, attempt, Policy(), Submission(1, "А"))
    db.refresh(state)
    assert (state.theta, state.theta_se) == pytest.approx((0.4132419283, 0.9106212762))

    answer = Submission(2, "Б")
    final = advance(db, user, attempt, Policy(), answer)
    assert final["reason"] == "precision" and final["requirements_met"]
    assert final["passed"] is None
    assert final == advance(db, user, attempt, Policy(), answer)
    assert final == start(db, user, assignment, 1, Policy())


def test_presentation_limit_across_attempts(db):
    user, assignment = seed(db, max_presentations=1)
    db.get(models.Assignment, assignment).max_attempts = 2
    first = start(db, user, assignment, 1, Policy())
    for position in range(1, 4):
        advance(db, user, first["attempt_id"], Policy(), Submission(position, None))
    final = start(db, user, assignment, 2, Policy())
    assert final["reason"] == "exhausted" and not final["requirements_met"]
    assert db.scalar(select(func.count()).select_from(models.AttemptItem)) == 3


def test_timeout(db):
    user, assignment = seed(db)
    first = start(db, user, assignment, 1, Policy())
    assigned = db.get(models.Assignment, assignment)
    assigned.available_from = datetime.now(UTC) - timedelta(days=2)
    assigned.deadline = datetime.now(UTC) - timedelta(days=1)
    final = advance(db, user, first["attempt_id"], Policy(), Submission(1, "А"))
    assert final["status"] == "expired" and final["theta"] is None
    assert db.scalar(select(models.AttemptItem.status)) == "skipped"


def test_mixed_calibration_rejected(db):
    with pytest.raises(DBAPIError, match="калибровк"):
        seed(db, mixed=True)


def test_immutable_published_version(db):
    seed(db)
    with pytest.raises(DBAPIError, match="черновик"):
        db.execute(delete(models.TestItem))


def test_publication_requires_usable_keys(db):
    def valid(kind, options, key):
        return db.scalar(select(func.valid_cat_key(kind, cast(options, JSONB), cast(key, JSONB))))

    assert valid("open", [], "да")
    assert valid("multiple", ["1", "2"], ["2", "1"])
    assert not valid("single", ["1", "2"], "3")
    assert not valid("multiple", ["1", "2"], ["1", "1"])
