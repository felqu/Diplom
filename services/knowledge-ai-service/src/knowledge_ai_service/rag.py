"""Эмбеддинги Ollama и поиск только по готовым редакциям."""

import math
import os
from uuid import UUID

import httpx
from sqlalchemy import select

from .models import Chunk, Revision


def embed(texts: list[str]) -> list[list[float]]:
    url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    key = os.getenv("OLLAMA_API_KEY")
    response = httpx.post(
        url.removesuffix("/api") + "/api/embed",
        headers={"Authorization": f"Bearer {key}"} if key else {},
        json={"model": os.getenv("EMBEDDING_MODEL", "bge-m3"), "input": texts, "truncate": False},
        timeout=float(os.getenv("LLM_TIMEOUT", "60")),
    )
    response.raise_for_status()
    vectors = response.json()["embeddings"]
    dimension = int(os.getenv("EMBEDDING_DIMENSION", "1024"))
    if len(vectors) != len(texts) or any(
        len(v) != dimension or not any(v) or not all(math.isfinite(n) for n in v) for v in vectors
    ):
        raise ValueError("Некорректные эмбеддинги")
    return vectors


def search(db, topic: str, revision_id: UUID | None) -> list[dict]:
    vector = embed([topic])[0]
    revisions = select(Revision.id).where(Revision.index_status == "indexed")
    if revision_id:
        revisions = revisions.where(Revision.id == revision_id)
    else:
        revisions = revisions.distinct(Revision.document_id).order_by(
            Revision.document_id, Revision.revision_no.desc()
        )
    query = (
        select(Chunk.id, Chunk.content)
        .where(Chunk.revision_id.in_(revisions), Chunk.embedding.is_not(None))
        .order_by(Chunk.embedding.cosine_distance(vector), Chunk.id)
        .limit(12)
    )
    with db.begin():
        return db.execute(query).mappings().all()
