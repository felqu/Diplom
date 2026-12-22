"""Хранение оригиналов в MinIO и атомарная публикация индекса."""

from io import BytesIO
from pathlib import Path
from uuid import UUID
from zipfile import ZipFile

from docx import Document
from knowledge_rpc.schemas import MAX_BYTES
from pypdf import PdfReader
from sqlalchemy import insert

from ...models import Chunk, Revision
from ...rag import embed
from ...storage import storage


def read_text(key: str) -> str:
    client, bucket = storage()
    response = client.get_object(bucket, key)
    try:
        data = response.read(MAX_BYTES + 1)
    finally:
        response.close()
        response.release_conn()
    return extract(data, Path(key).suffix.lower())


def extract(data: bytes, suffix: str) -> str:
    if len(data) > MAX_BYTES:
        raise ValueError("Документ превышает 25 МБ")
    if suffix == ".txt":
        text = data.decode("utf-8-sig")
    elif suffix == ".docx":
        with ZipFile(BytesIO(data)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > 4 * MAX_BYTES:
                raise ValueError("Превышен лимит распаковки")
        doc = Document(BytesIO(data))
        parts = [p.text for p in doc.paragraphs]
        parts.extend(" ".join(c.text for c in row.cells) for t in doc.tables for row in t.rows)
        text = "\n".join(parts)
    elif suffix == ".pdf":
        text = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(data)).pages)
    else:
        raise ValueError("Неизвестный формат")
    text = text.replace("\x00", "").strip()
    if not text:
        raise ValueError("Пустой документ")
    return text


def chunks(text: str, size: int = 1500, overlap: int = 180):
    if not 0 <= overlap < size // 2:
        raise ValueError("Некорректный размер перекрытия")
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            for sep in ("\n", " "):
                cut = text.rfind(sep, start + size // 2, end)
                if cut > start:
                    end = cut
                    break
        if part := text[start:end].strip():
            yield part
        if end == len(text):
            break
        start = end - overlap


def index_revision(db, revision_id: UUID, key: str):
    parts = list(chunks(read_text(key)))
    if not parts:
        raise ValueError("Нет фрагментов")
    rows = []
    for offset in range(0, len(parts), 16):
        batch = parts[offset : offset + 16]
        for i, (part, vector) in enumerate(zip(batch, embed(batch), strict=True), start=offset + 1):
            rows.append(
                {"revision_id": revision_id, "position": i, "content": part, "embedding": vector}
            )
    with db.begin():
        db.execute(insert(Chunk), rows)
        db.get(Revision, revision_id).index_status = "indexed"
