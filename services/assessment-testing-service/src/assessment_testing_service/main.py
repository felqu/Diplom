import os
from typing import Annotated
from uuid import UUID

import httpx
import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, PositiveInt

from .application.attempts import AttemptError, Submission, advance, start
from .domain.cat import Policy

app = FastAPI(title="assessment-testing-service", version="0.2.0")
policy = Policy(
    min_answers=int(os.getenv("CAT_MIN_ANSWERS", "5")),
    max_items=int(os.getenv("CAT_MAX_ITEMS", "30")),
    target_se=float(os.getenv("CAT_TARGET_SE", "0.35")),
    pass_theta=float(os.environ["CAT_PASS_THETA"]) if os.getenv("CAT_PASS_THETA") else None,
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "assessment-testing-service"}


def employee(authorization: str = Header(default="")) -> UUID:
    url = os.environ["IDENTITY_ORGANIZATION_SERVICE_URL"]
    try:
        response = httpx.get(f"{url}/me", headers={"Authorization": authorization}, timeout=5)
        if response.status_code == 401:
            raise HTTPException(401, "Требуется вход", headers={"WWW-Authenticate": "Basic"})
        response.raise_for_status()
        return UUID(response.json()["id"])
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise HTTPException(503, "Сервис авторизации недоступен") from exc


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position: PositiveInt
    response: str | list[str] | None


def transaction(operation, *args):
    try:
        with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as db:
            return operation(db, *args)
    except AttemptError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@app.post("/assignments/{assignment_id}/attempts/{number}")
def start_or_resume(
    assignment_id: UUID, number: PositiveInt, user: Annotated[UUID, Depends(employee)]
):
    return transaction(start, user, assignment_id, number, policy)


@app.post("/attempts/{attempt_id}/answers")
def submit(attempt_id: UUID, answer: Answer, user: Annotated[UUID, Depends(employee)]):
    return transaction(
        advance, user, attempt_id, policy, Submission(answer.position, answer.response)
    )
