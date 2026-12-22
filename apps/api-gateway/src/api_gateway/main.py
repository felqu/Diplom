import os
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.security import HTTPBasic
from pydantic import PositiveInt

from . import knowledge

app = FastAPI(
    title="Платформа тестирования персонала", version="0.2.0", lifespan=knowledge.lifespan
)
app.include_router(knowledge.router)
credentials = Depends(HTTPBasic())


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "api-gateway"}


async def forward(request: Request, path: str, body=None):
    url = os.environ["ASSESSMENT_TESTING_SERVICE_URL"] + path
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            result = await client.post(
                url,
                json=body,
                headers={"Authorization": request.headers["authorization"]},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Тестирование временно недоступно") from exc
    headers = {"WWW-Authenticate": "Basic"} if result.status_code == 401 else {}
    return Response(
        result.content,
        result.status_code,
        headers,
        media_type=result.headers.get("content-type"),
    )


@app.post("/assignments/{assignment_id}/attempts/{number}", dependencies=[credentials])
async def start_or_resume(request: Request, assignment_id: UUID, number: PositiveInt):
    return await forward(request, f"/assignments/{assignment_id}/attempts/{number}")


@app.post("/attempts/{attempt_id}/answers", dependencies=[credentials])
async def submit(request: Request, attempt_id: UUID, answer: dict):
    return await forward(request, f"/attempts/{attempt_id}/answers", answer)
