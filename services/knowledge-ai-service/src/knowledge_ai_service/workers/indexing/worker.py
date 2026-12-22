"""Потребитель knowledge.index."""

import logging

from sqlalchemy.exc import InterfaceError, OperationalError

from ... import db, rpc
from ...models import Revision
from .. import runner
from .documents import index_revision


def execute(revision_id, *, last_attempt=False):
    with db.job_session(rpc.INDEX, revision_id) as session:
        with session.begin():
            revision = session.get(Revision, revision_id)
            if not revision:
                return {"error": "not_found", "revision_id": revision_id}
        if revision.index_status == "pending":
            try:
                index_revision(session, revision_id, revision.object_key)
            except (OperationalError, InterfaceError):
                raise
            except Exception as exc:
                if not last_attempt and isinstance(exc, runner.TRANSIENT):
                    raise
                logging.getLogger(__name__).error(
                    "Индексация %s: %s", revision_id, type(exc).__name__
                )
                with session.begin():
                    revision.index_status = "failed"
        with session.begin():
            return dict(db.revision_status(session, revision_id))


if __name__ == "__main__":
    runner.run(rpc.INDEX, execute)
