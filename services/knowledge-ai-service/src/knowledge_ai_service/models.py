"""Шесть таблиц из migrations/001_initial.sql."""

from datetime import datetime
from typing import Annotated, ClassVar
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

PrimaryKey = Annotated[UUID, mapped_column(primary_key=True, server_default=func.gen_random_uuid())]
Created = Annotated[datetime, mapped_column(DateTime(timezone=True), server_default=func.now())]


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict] = {str: Text, dict: JSONB}


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[PrimaryKey]
    title: Mapped[str]
    section: Mapped[str | None]


class Revision(Base):
    __tablename__ = "document_revisions"
    __table_args__ = (
        UniqueConstraint("document_id", "revision_no"),
        CheckConstraint("revision_no > 0"),
        CheckConstraint("index_status IN ('pending','indexed','failed')"),
    )
    id: Mapped[PrimaryKey]
    document_id: Mapped[UUID] = mapped_column(ForeignKey("documents.id"))
    revision_no: Mapped[int]
    object_key: Mapped[str] = mapped_column(unique=True)
    index_status: Mapped[str] = mapped_column(server_default="pending")
    created_at: Mapped[Created]


class Chunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (UniqueConstraint("revision_id", "position"), CheckConstraint("position > 0"))
    id: Mapped[PrimaryKey]
    revision_id: Mapped[UUID] = mapped_column(ForeignKey("document_revisions.id"))
    position: Mapped[int]
    content: Mapped[str]
    embedding: Mapped[list[float] | None] = mapped_column(Vector)


class Generation(Base):
    __tablename__ = "generation_requests"
    __table_args__ = (
        CheckConstraint("topic IS NULL OR btrim(topic) <> ''"),
        CheckConstraint("input_text IS NULL OR btrim(input_text) <> ''"),
        CheckConstraint("topic IS NOT NULL OR input_text IS NOT NULL"),
        CheckConstraint("jsonb_typeof(parameters) = 'object'"),
        CheckConstraint("status IN ('queued','running','completed','failed')"),
    )
    id: Mapped[PrimaryKey]
    requested_by: Mapped[UUID]
    topic: Mapped[str | None]
    input_text: Mapped[str | None]
    parameters: Mapped[dict] = mapped_column(server_default=text("'{}'::jsonb"))
    status: Mapped[str] = mapped_column(server_default="queued")
    created_at: Mapped[Created]


class QuestionDraft(Base):
    __tablename__ = "question_drafts"
    __table_args__ = (
        CheckConstraint("jsonb_typeof(content) = 'object'"),
        CheckConstraint("review_status IN ('pending','approved','rejected')"),
        CheckConstraint("""(review_status='pending' AND reviewed_by IS NULL AND reviewed_at IS NULL)
            OR (review_status IN ('approved','rejected') AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)"""),
    )
    id: Mapped[PrimaryKey]
    request_id: Mapped[UUID] = mapped_column(ForeignKey("generation_requests.id"))
    content: Mapped[dict]
    review_status: Mapped[str] = mapped_column(server_default="pending")
    reviewed_by: Mapped[UUID | None]
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DraftSource(Base):
    __tablename__ = "draft_sources"
    draft_id: Mapped[UUID] = mapped_column(
        ForeignKey("question_drafts.id", ondelete="CASCADE"), primary_key=True
    )
    chunk_id: Mapped[UUID] = mapped_column(ForeignKey("document_chunks.id"), primary_key=True)
