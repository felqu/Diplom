"""Модели банка заданий, назначений и попыток."""

from datetime import datetime
from typing import Annotated, ClassVar
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

PrimaryKey = Annotated[UUID, mapped_column(primary_key=True, server_default=func.gen_random_uuid())]
Answer = str | list[str]


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict] = {
        datetime: DateTime(timezone=True),
        str: Text,
        float: Double,
        dict: JSONB(none_as_null=True),
    }


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[PrimaryKey]
    name: Mapped[str] = mapped_column(unique=True)


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[PrimaryKey]
    approved_draft_id: Mapped[UUID | None] = mapped_column(
        unique=True,
        comment="UUID согласованного черновика из базы знаний. NULL для вопроса, созданного вручную.",
    )


class QuestionVersion(Base):
    __tablename__ = "question_versions"
    __table_args__ = (
        UniqueConstraint("question_id", "version_no"),
        CheckConstraint("version_no > 0"),
        CheckConstraint("question_type IN ('single', 'multiple', 'open')"),
        CheckConstraint("jsonb_typeof(options) = 'array'"),
        CheckConstraint(
            "question_type = 'open' OR (jsonb_array_length(options) >= 2 "
            "AND answer_key IS NOT NULL AND answer_key <> 'null'::jsonb)"
        ),
        CheckConstraint("irt_a > 0 AND irt_a < 'Infinity'::double precision"),
        CheckConstraint(
            "irt_b > '-Infinity'::double precision AND irt_b < 'Infinity'::double precision"
        ),
        CheckConstraint("btrim(calibration_version) <> ''"),
        CheckConstraint("num_nonnulls(irt_a, irt_b, calibration_version) IN (0, 3)"),
    )

    id: Mapped[PrimaryKey]
    question_id: Mapped[UUID] = mapped_column(ForeignKey("questions.id"))
    version_no: Mapped[int]
    topic_id: Mapped[UUID] = mapped_column(ForeignKey("topics.id"))
    question_type: Mapped[str]
    content: Mapped[str]
    options: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    answer_key: Mapped[Answer | None] = mapped_column(JSONB(none_as_null=True), deferred=True)
    grading_criteria: Mapped[dict | None]
    irt_a: Mapped[float | None]
    irt_b: Mapped[float | None]
    calibration_version: Mapped[str | None]

    question: Mapped[Question] = relationship()
    topic: Mapped[Topic] = relationship()


class Test(Base):
    __tablename__ = "tests"

    id: Mapped[PrimaryKey]
    title: Mapped[str]


class TestVersion(Base):
    __tablename__ = "test_versions"
    __table_args__ = (
        UniqueConstraint("test_id", "version_no"),
        CheckConstraint("version_no > 0"),
        CheckConstraint("status IN ('draft', 'published')"),
        CheckConstraint("(status = 'published') = (published_at IS NOT NULL)"),
    )

    id: Mapped[PrimaryKey]
    test_id: Mapped[UUID] = mapped_column(ForeignKey("tests.id"))
    version_no: Mapped[int]
    status: Mapped[str] = mapped_column(server_default="draft")
    published_at: Mapped[datetime | None]

    test: Mapped[Test] = relationship()


class TestItem(Base):
    __tablename__ = "test_items"
    __table_args__ = (
        UniqueConstraint("test_version_id", "position"),
        UniqueConstraint("id", "test_version_id"),
        CheckConstraint("position > 0"),
        CheckConstraint("max_presentations > 0"),
    )

    id: Mapped[PrimaryKey]
    test_version_id: Mapped[UUID] = mapped_column(ForeignKey("test_versions.id"))
    question_version_id: Mapped[UUID] = mapped_column(ForeignKey("question_versions.id"))
    position: Mapped[int]
    max_presentations: Mapped[int | None] = mapped_column(
        comment="Лимит показов задания во всех попытках версии. NULL без ограничения."
    )

    version: Mapped[TestVersion] = relationship()
    question: Mapped[QuestionVersion] = relationship()


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (
        UniqueConstraint("id", "test_version_id"),
        CheckConstraint("max_attempts > 0"),
        CheckConstraint("time_limit_minutes > 0"),
        CheckConstraint("deadline > available_from"),
    )

    id: Mapped[PrimaryKey]
    test_version_id: Mapped[UUID] = mapped_column(ForeignKey("test_versions.id"))
    employee_id: Mapped[UUID] = mapped_column(
        comment="UUID получателя назначения из сервиса оргструктуры."
    )
    assigned_by: Mapped[UUID] = mapped_column(comment="UUID пользователя, создавшего назначение.")
    source_group_id: Mapped[UUID | None] = mapped_column(
        comment="UUID группы из сервиса оргструктуры для группового назначения."
    )
    available_from: Mapped[datetime] = mapped_column(server_default=func.now())
    deadline: Mapped[datetime]
    max_attempts: Mapped[int] = mapped_column(server_default="1")
    time_limit_minutes: Mapped[int | None]

    version: Mapped[TestVersion] = relationship()


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (
        UniqueConstraint("assignment_id", "attempt_no"),
        UniqueConstraint("id", "test_version_id"),
        ForeignKeyConstraint(
            ["assignment_id", "test_version_id"], ["assignments.id", "assignments.test_version_id"]
        ),
        Index(
            "one_open_attempt",
            "assignment_id",
            unique=True,
            postgresql_where=text("status = 'in_progress'"),
        ),
        CheckConstraint("attempt_no > 0"),
        CheckConstraint("status IN ('in_progress', 'completed', 'expired')"),
        CheckConstraint("finished_at >= started_at"),
        CheckConstraint("(status = 'in_progress') = (finished_at IS NULL)"),
        CheckConstraint(
            "theta > '-Infinity'::double precision AND theta < 'Infinity'::double precision"
        ),
        CheckConstraint("theta_se > 0 AND theta_se < 'Infinity'::double precision"),
        CheckConstraint("(theta IS NULL) = (theta_se IS NULL)"),
        CheckConstraint("jsonb_typeof(proctoring_result) = 'object'"),
        CheckConstraint("jsonb_typeof(cat_policy) = 'object'"),
        CheckConstraint("reason IN ('precision', 'confidence', 'limit', 'expired', 'exhausted')"),
        CheckConstraint(
            "finished_at IS NOT NULL OR (passed IS NULL AND reason IS NULL AND requirements_met IS NULL)",
            name="final_result_only",
        ),
    )

    id: Mapped[PrimaryKey]
    assignment_id: Mapped[UUID]
    test_version_id: Mapped[UUID]
    attempt_no: Mapped[int]
    status: Mapped[str] = mapped_column(server_default="in_progress")
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]
    theta: Mapped[float | None] = mapped_column(
        comment="Текущая или итоговая EAP-оценка подготовленности."
    )
    theta_se: Mapped[float | None] = mapped_column(
        comment="Апостериорное стандартное отклонение подготовленности."
    )
    passed: Mapped[bool | None] = mapped_column(
        comment="Признак успешной сдачи. NULL для диагностики или до принятия решения."
    )
    proctoring_result: Mapped[dict | None]
    cat_policy: Mapped[dict | None] = mapped_column(comment="Параметры CAT при создании попытки.")
    reason: Mapped[str | None]
    requirements_met: Mapped[bool | None] = mapped_column(
        comment="Выполнены требования к точности, числу ответов и охвату тем."
    )

    assignment: Mapped[Assignment] = relationship()
    items: Mapped[list["AttemptItem"]] = relationship(order_by="AttemptItem.position")


class AttemptItem(Base):
    __tablename__ = "attempt_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["attempt_id", "test_version_id"], ["attempts.id", "attempts.test_version_id"]
        ),
        ForeignKeyConstraint(
            ["test_item_id", "test_version_id"], ["test_items.id", "test_items.test_version_id"]
        ),
        Index("one_presentation", "attempt_id", "test_item_id", unique=True),
        Index(
            "one_pending_item",
            "attempt_id",
            unique=True,
            postgresql_where=text("status = 'presented'"),
        ),
        Index("presentations_by_item", "test_item_id"),
        CheckConstraint("position > 0"),
        CheckConstraint("status IN ('presented', 'answered', 'skipped')"),
        CheckConstraint("response IS NULL OR response <> 'null'::jsonb"),
        CheckConstraint("(status = 'answered') = (response IS NOT NULL)"),
        CheckConstraint("(status = 'answered') = (answered_at IS NOT NULL)"),
        CheckConstraint("answered_at >= presented_at"),
        CheckConstraint("status = 'answered' OR is_correct IS NULL"),
    )

    attempt_id: Mapped[UUID] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    test_item_id: Mapped[UUID]
    test_version_id: Mapped[UUID] = mapped_column(
        comment="Составные FK обеспечивают принадлежность задания к версии теста этой попытки."
    )
    status: Mapped[str] = mapped_column(server_default="presented")
    response: Mapped[Answer | None] = mapped_column(JSONB(none_as_null=True))
    is_correct: Mapped[bool | None] = mapped_column(
        comment="Бинарная оценка ответа для 2PL. NULL до проверки и для пропусков."
    )
    presented_at: Mapped[datetime] = mapped_column(server_default=func.now())
    answered_at: Mapped[datetime | None]

    item: Mapped[TestItem] = relationship(viewonly=True)
