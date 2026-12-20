"""Интеграционные тесты работают в изолированной схеме с откатом транзакции."""

import os
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import dict_row

from assessment_testing_service.application.attempts import AttemptError, Submission, advance, start
from assessment_testing_service.domain.cat import Policy

pytestmark = pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Нужен PostgreSQL")


@pytest.fixture
def db():
    with (
        psycopg.connect(os.environ["TEST_DATABASE_URL"], row_factory=dict_row) as conn,
        conn.transaction(force_rollback=True),
    ):
        schema = sql.Identifier("cat_" + uuid4().hex)
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(schema))
        migration = Path(__file__).parents[2] / "migrations/001_initial.sql"
        ddl = migration.read_text().split("BEGIN;", 1)[1].rsplit("COMMIT;", 1)[0]
        conn.execute(ddl)
        yield conn


def seed(db, mixed=False):
    user, topic, version, assignment = [uuid4() for _ in range(4)]
    db.execute("INSERT INTO topics VALUES (%s, 'Тема')", (topic,))
    test = db.execute("INSERT INTO tests(title) VALUES ('CAT') RETURNING id").fetchone()["id"]
    db.execute("INSERT INTO test_versions(id,test_id,version_no) VALUES (%s,%s,1)", (version, test))
    for index, b in enumerate([0, -1, 1], start=1):
        question = db.execute("INSERT INTO questions DEFAULT VALUES RETURNING id").fetchone()["id"]
        q = db.execute(
            """
            INSERT INTO question_versions(question_id,version_no,topic_id,question_type,content,
                                          options,answer_key,irt_a,irt_b,calibration_version)
            VALUES (%s,1,%s,'single',%s,'["А","Б"]','"А"',1,%s,%s) RETURNING id
        """,
            (question, topic, f"b={b}", b, "other" if mixed and index == 3 else "v1"),
        ).fetchone()["id"]
        db.execute(
            "INSERT INTO test_items(test_version_id,question_version_id,position) VALUES(%s,%s,%s)",
            (version, q, index),
        )
    db.execute("UPDATE test_versions SET status='published' WHERE id=%s", (version,))
    db.execute(
        """INSERT INTO assignments(id,test_version_id,employee_id,assigned_by,deadline)
                VALUES (%s,%s,%s,%s,now()+interval '1 day')""",
        (assignment, version, user, uuid4()),
    )
    return user, assignment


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
    assert db.execute("SELECT count(*) AS n FROM attempt_items").fetchone()["n"] == 3
    with pytest.raises(AttemptError):
        start(db, user, assignment, 2, policy)


def test_timeout(db):
    user, assignment = seed(db)
    first = start(db, user, assignment, 1, Policy())
    db.execute(
        "UPDATE assignments SET available_from=now()-interval '2 days',deadline=now()-interval '1 day'"
    )
    final = advance(db, user, first["attempt_id"], Policy(), Submission(1, "А"))
    assert final["status"] == "expired" and final["theta"] is None
    assert db.execute("SELECT status FROM attempt_items").fetchone()["status"] == "skipped"


def test_mixed_calibration_rejected(db):
    with pytest.raises(psycopg.errors.RaiseException, match="калибровк"):
        seed(db, mixed=True)


def test_immutable_published_version(db):
    seed(db)
    with pytest.raises(psycopg.errors.RaiseException, match="черновик"):
        db.execute("DELETE FROM test_items")


def test_publication_requires_usable_keys(db):
    checks = db.execute("""
        SELECT valid_cat_key('open','[]','"да"') AS free,
               valid_cat_key('multiple','["1","2"]','["2","1"]') AS many,
               valid_cat_key('single','["1","2"]','"3"') AS missing,
               valid_cat_key('multiple','["1","2"]','["1","1"]') AS duplicate
    """).fetchone()
    assert checks == {"free": True, "many": True, "missing": False, "duplicate": False}
