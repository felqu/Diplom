from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Kind = Literal["single", "multiple", "open"]


class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["document", "topic", "text"]
    revision_id: UUID | None = None
    question_type: Kind = "single"
    count: int = Field(default=1, ge=1, le=12)
    difficulty: Literal["low", "medium", "high"] = "medium"
    instructions: str = Field(default="", max_length=1000)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    topic: str | None = Field(default=None, min_length=1, max_length=500)
    input_text: str | None = Field(default=None, min_length=1, max_length=12000)
    parameters: Parameters

    @model_validator(mode="after")
    def check_source(self) -> Self:
        p = self.parameters
        if (p.mode == "document") != bool(p.revision_id):
            raise ValueError("revision_id нужен только для document")
        if (p.mode == "text") != bool(self.input_text):
            raise ValueError("input_text нужен только для text")
        if p.mode == "topic" and not self.topic:
            raise ValueError("Не указана тема")
        return self


MAX_BYTES = 25 * 1024 * 1024
FORMATS = {".pdf", ".docx", ".txt"}
CONTROL = "knowledge.rpc"


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUID


class RevisionRef(Command):
    revision_id: UUID


class Upload(RevisionRef):
    suffix: Literal[".pdf", ".docx", ".txt"]
    document_id: UUID | None = None

    @property
    def key(self):
        return f"revisions/{self.user_id}/{self.revision_id}{self.suffix}"


class Register(Upload):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    section: str | None = None
    wait: int = Field(default=0, ge=0, le=5)

    @model_validator(mode="after")
    def validate_title(self) -> Self:
        if not self.document_id and not (self.title or "").strip():
            raise ValueError("Укажите название")
        return self


class GenerationRef(Command):
    request_id: UUID


class Generate(GenerationRef):
    request: Request
    wait: int = Field(default=0, ge=0, le=5)


class UploadLink(BaseModel):
    url: str


class RevisionStatus(BaseModel):
    revision_id: UUID
    index_status: Literal["indexed", "pending", "failed"]
    chunk_count: int


class GenerationStatus(BaseModel):
    request_id: UUID
    status: Literal["queued", "running", "failed", "completed"]
    generated_count: int


class Results(GenerationStatus):
    requested_count: int
    drafts: list[dict]


class RevisionAccepted(BaseModel):
    revision_id: UUID
    document_id: UUID
    revision_no: int
    result: RevisionStatus | None = None


class GenerationAccepted(BaseModel):
    request_id: UUID
    result: GenerationStatus | None = None


class Failure(BaseModel):
    error: Literal["not_found", "invalid", "not_indexed", "unavailable", "publish_unconfirmed"]


METHODS = {
    "prepare_upload": (Upload, UploadLink),
    "create_revision": (Register, RevisionAccepted),
    "revision_status": (RevisionRef, RevisionStatus),
    "create_generation": (Generate, GenerationAccepted),
    "generation_status": (GenerationRef, Results),
}
