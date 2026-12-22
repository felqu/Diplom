"""Потребитель knowledge.generate."""

import logging

from sqlalchemy import select
from sqlalchemy.exc import InterfaceError, OperationalError

from ... import db, rpc
from ...models import Generation, QuestionDraft
from .. import runner
from .questions import generate_questions


def execute(request_id, *, last_attempt=False):
    with db.job_session(rpc.GENERATE, request_id) as session:
        with session.begin():
            request = session.get(Generation, request_id)
            if not request:
                return {"error": "not_found", "request_id": request_id}
        if request.status in {"queued", "running"}:
            try:
                generate_questions(session, request)
            except (OperationalError, InterfaceError):
                raise
            except Exception as exc:
                if not last_attempt and isinstance(exc, runner.TRANSIENT):
                    raise
                logging.getLogger(__name__).error(
                    "Генерация %s: %s", request_id, type(exc).__name__
                )
                with session.begin():
                    exists = session.scalar(
                        select(QuestionDraft.id)
                        .where(QuestionDraft.request_id == request_id)
                        .limit(1)
                    )
                    request.status = "completed" if exists else "failed"
        with session.begin():
            return dict(db.generation_status(session, request_id))


if __name__ == "__main__":
    runner.run(rpc.GENERATE, execute)
