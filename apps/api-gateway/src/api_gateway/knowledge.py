"""HTTP API базы знаний. Обмен с сервисом идёт через knowledge.rpc."""

import asyncio
import os
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

import aio_pika
import httpx
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, UploadFile
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from knowledge_rpc import client, schemas

router = APIRouter(tags=["База знаний"])


@asynccontextmanager
async def lifespan(app):
    async with AsyncExitStack() as stack:
        app.state.stack = stack
        app.state.lock = asyncio.Lock()
        app.state.knowledge = None
        yield


async def current_user(
    request: Request, credentials: Annotated[HTTPBasicCredentials, Depends(HTTPBasic())]
) -> UUID:
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(
                os.environ["IDENTITY_ORGANIZATION_SERVICE_URL"] + "/me",
                headers={"Authorization": request.headers["Authorization"]},
            )
        if response.status_code == 401:
            raise HTTPException(401, "Ошибка входа", headers={"WWW-Authenticate": "Basic"})
        response.raise_for_status()
        return UUID(response.json()["id"])
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, "Не удалось проверить пользователя") from exc


User = Annotated[UUID, Depends(current_user)]
Wait = Annotated[int, Query(ge=0, le=5)]


def uncertain_result(method, command, error):
    detail = {"error": error}
    if method == "create_revision":
        detail.update(
            revision_id=str(command.revision_id), status_url=f"/revisions/{command.revision_id}"
        )
    elif method == "create_generation":
        detail.update(
            request_id=str(command.request_id),
            status_url=f"/generation-requests/{command.request_id}",
        )
    return detail


async def invoke(request: Request, method, command):
    state = request.app.state
    try:
        async with state.lock:
            if state.knowledge is None:
                state.knowledge = await state.stack.enter_async_context(client.connect())
        response = await state.knowledge.request(method, command)
    except TimeoutError as exc:
        raise HTTPException(504, uncertain_result(method, command, "rpc_timeout")) from exc
    except (aio_pika.exceptions.AMQPException, OSError, KeyError, ValueError) as exc:
        raise HTTPException(503, "Сервис базы знаний недоступен") from exc
    if isinstance(response, schemas.Failure):
        if response.error == "publish_unconfirmed":
            raise HTTPException(503, uncertain_result(method, command, response.error))
        code = {"not_found": 404, "not_indexed": 409, "invalid": 422, "unavailable": 503}[
            response.error
        ]
        raise HTTPException(code, response.error)
    return response


async def save_document(request, user, file, wait, title=None, section=None, document_id=None):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in schemas.FORMATS:
        raise HTTPException(415, "Поддерживаются PDF, DOCX и TXT")
    data = await file.read(schemas.MAX_BYTES + 1)
    if len(data) > schemas.MAX_BYTES:
        raise HTTPException(413, "Документ превышает 25 МБ")
    if not data:
        raise HTTPException(422, "Пустой файл")
    upload = schemas.Upload(
        user_id=user, revision_id=uuid4(), document_id=document_id, suffix=suffix
    )
    link = await invoke(request, "prepare_upload", upload)
    # Принимаем URL только от настроенного MinIO и только на созданный ключ.
    url = httpx.URL(link.url)
    origin = httpx.URL(os.environ["MINIO_ORIGIN"])
    if (
        (url.scheme, url.host, url.port) != (origin.scheme, origin.host, origin.port)
        or url.userinfo
        or not url.path.endswith("/" + upload.key)
    ):
        raise HTTPException(502, "Некорректный адрес хранилища")
    try:
        async with httpx.AsyncClient(timeout=30, trust_env=False) as http:
            result = await http.put(url, content=data)
            result.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Хранилище документов недоступно") from exc
    cmd = schemas.Register(**upload.model_dump(), title=title, section=section, wait=wait)
    accepted = await invoke(request, "create_revision", cmd)
    return {
        **accepted.model_dump(exclude_none=True),
        "status_url": f"/revisions/{accepted.revision_id}",
    }


@router.post("/documents", status_code=202)
async def new_document(
    request: Request,
    user: User,
    file: UploadFile,
    wait: Wait = 0,
    title: str = Form(max_length=500),
    section: str | None = Form(None),
):
    if not title.strip():
        raise HTTPException(422, "Укажите название")
    return await save_document(request, user, file, wait, title.strip(), section)


@router.post("/documents/{document_id}/revisions", status_code=202)
async def new_revision(
    request: Request, document_id: UUID, user: User, file: UploadFile, wait: Wait = 0
):
    return await save_document(request, user, file, wait, document_id=document_id)


@router.get("/revisions/{revision_id}")
async def revision_status(
    request: Request, revision_id: UUID, user: User
) -> schemas.RevisionStatus:
    return await invoke(
        request, "revision_status", schemas.RevisionRef(user_id=user, revision_id=revision_id)
    )


@router.post("/generation-requests", status_code=202)
async def new_generation(request: Request, body: schemas.Request, user: User, wait: Wait = 0):
    cmd = schemas.Generate(user_id=user, request_id=uuid4(), request=body, wait=wait)
    accepted = await invoke(request, "create_generation", cmd)
    return {
        **accepted.model_dump(exclude_none=True),
        "status_url": f"/generation-requests/{accepted.request_id}",
    }


@router.get("/generation-requests/{request_id}")
async def generation_status(request: Request, request_id: UUID, user: User) -> schemas.Results:
    return await invoke(
        request, "generation_status", schemas.GenerationRef(user_id=user, request_id=request_id)
    )
