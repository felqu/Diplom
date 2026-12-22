import os
from contextlib import contextmanager
from functools import cache

from sqlalchemy import create_engine, func, select, text
from sqlalchemy.dialects.postgresql import array
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from . import rpc
from .models import Chunk, Document, DraftSource, Generation, QuestionDraft, Revision


@cache
def engine():
    url = make_url(os.environ["DATABASE_URL"]).set(drivername="postgresql+psycopg")
    # Закрытие выделенного соединения гарантирует снятие сессионной блокировки.
    return create_engine(url, poolclass=NullPool, connect_args={"connect_timeout": 5})


@cache
def sessions():
    return sessionmaker(engine(), expire_on_commit=False)


@contextmanager
def job_session(method, job_id):
    with engine().connect() as conn, sessions()(bind=conn) as session:
        with session.begin():
            session.execute(
                text("SELECT pg_advisory_lock(hashtextextended(:key, 0))"),
                {"key": f"{method}:{job_id}"},
            )
        yield session


def check_document(document_id):
    if document_id:
        with sessions().begin() as db:
            if not db.get(Document, document_id):
                raise LookupError("document")


def lock_submission(db, job_id):
    # Если RPC-ответ потерялся после COMMIT, повтор возвращает исходную запись.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": f"submit:{job_id}"}
    )


def create_revision(revision_id, title, section, key, document_id=None):
    with sessions().begin() as db:
        lock_submission(db, revision_id)
        existing = db.get(Revision, revision_id)
        if existing:
            if existing.object_key != key:
                raise LookupError("revision")
            return {
                "id": existing.id,
                "document_id": existing.document_id,
                "revision_no": existing.revision_no,
            }
        if document_id:
            if not db.get(Document, document_id, with_for_update=True):
                raise LookupError
        else:
            document = Document(title=title, section=section)
            db.add(document)
            db.flush()
            document_id = document.id
        latest = db.scalar(
            select(func.max(Revision.revision_no)).where(Revision.document_id == document_id)
        )
        revision = Revision(
            id=revision_id, document_id=document_id, revision_no=(latest or 0) + 1, object_key=key
        )
        db.add(revision)
        db.flush()
        return {"id": revision.id, "document_id": document_id, "revision_no": revision.revision_no}


def create_request(request_id, user_id, request):
    p = request.parameters
    topic = request.topic
    with sessions().begin() as db:
        lock_submission(db, request_id)
        existing = db.get(Generation, request_id)
        if existing:
            if existing.requested_by != user_id:
                raise LookupError("generation")
            return existing.id
        if p.revision_id:
            revision = db.get(Revision, p.revision_id)
            if not revision:
                raise LookupError
            if revision.index_status != "indexed":
                raise ValueError("Редакция ещё не проиндексирована")
            topic = topic or db.get(Document, revision.document_id).title
        job = Generation(
            id=request_id,
            requested_by=user_id,
            topic=topic,
            input_text=request.input_text,
            parameters=p.model_dump(mode="json"),
        )
        db.add(job)
        db.flush()
        return job.id


def revision_status(db, job_id):
    count = select(func.count()).where(Chunk.revision_id == Revision.id).scalar_subquery()
    return (
        db.execute(
            select(
                Revision.id.label("revision_id"), Revision.index_status, count.label("chunk_count")
            ).where(Revision.id == job_id)
        )
        .mappings()
        .one_or_none()
    )


def generation_status(db, job_id):
    count = select(func.count()).where(QuestionDraft.request_id == Generation.id).scalar_subquery()
    return (
        db.execute(
            select(
                Generation.id.label("request_id"), Generation.status, count.label("generated_count")
            ).where(Generation.id == job_id)
        )
        .mappings()
        .one_or_none()
    )


def results(user_id, job_id):
    with sessions().begin() as db:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
        job = db.scalar(
            select(Generation).where(Generation.id == job_id, Generation.requested_by == user_id)
        )
        if not job:
            return None
        chunks = (
            select(func.array_agg(DraftSource.chunk_id))
            .where(DraftSource.draft_id == QuestionDraft.id)
            .scalar_subquery()
        )
        drafts = (
            db.execute(
                select(
                    QuestionDraft.id,
                    QuestionDraft.content,
                    QuestionDraft.review_status,
                    func.coalesce(chunks, array([], type_=Chunk.id.type)).label("chunk_ids"),
                )
                .where(QuestionDraft.request_id == job_id)
                .order_by(QuestionDraft.id)
            )
            .mappings()
            .all()
        )
        return {
            "request_id": job.id,
            "status": job.status,
            "generated_count": len(drafts),
            "requested_count": job.parameters.get("count", 1),
            "drafts": [dict(d) for d in drafts],
        }


def stale_jobs():
    # Пока воркер обрабатывает редакцию, она ещё pending. Его блокировку пропускаем.
    jobs = {rpc.INDEX: [], rpc.GENERATE: []}
    with sessions().begin() as db:
        rows = db.execute(
            text("""
            WITH jobs AS (
                SELECT CAST(:idx AS text) AS method, id, created_at FROM document_revisions
                WHERE index_status='pending'
                UNION ALL
                SELECT CAST(:gen AS text), id, created_at FROM generation_requests WHERE status IN ('queued','running')
            )
            SELECT method, id FROM jobs
            WHERE created_at < now() - interval '1 minute'
              AND pg_try_advisory_xact_lock(hashtextextended(method || ':' || id::text, 0))
            ORDER BY created_at LIMIT 50
            """),
            {"idx": rpc.INDEX, "gen": rpc.GENERATE},
        )
        for row in rows:
            jobs[row.method].append(row.id)
    return jobs
