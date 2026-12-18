from datetime import datetime
from enum import StrEnum

from pydantic import Field, HttpUrl

from backend.schemas.agents import StrictModel


class NotebookSourceType(StrEnum):
    DOCUMENT = "document"
    IMAGE = "image"
    WEB = "web"


class NotebookSourceStatus(StrEnum):
    QUEUED = "queued"
    INDEXING = "indexing"
    AVAILABLE = "available"
    DELETING = "deleting"
    FAILED = "failed"


class NotebookMessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class NotebookCreateRequest(StrictModel):
    title: str = Field(min_length=1, max_length=120)


class NotebookUpdateRequest(StrictModel):
    title: str = Field(min_length=1, max_length=120)


class NotebookResponse(StrictModel):
    notebook_id: str
    title: str
    created_at: datetime
    updated_at: datetime


class NotebookSourceResponse(StrictModel):
    source_id: str
    notebook_id: str
    name: str
    source_type: NotebookSourceType
    status: NotebookSourceStatus
    content_type: str | None = None
    source_url: str | None = None
    size_bytes: int | None = None
    error_detail: str | None = None
    created_at: datetime
    updated_at: datetime


class NotebookUrlSourceRequest(StrictModel):
    name: str = Field(min_length=1, max_length=255)
    url: HttpUrl
    authorized_to_crawl: bool


class NotebookChatRequest(StrictModel):
    question: str = Field(min_length=1, max_length=8000)


class NotebookCitation(StrictModel):
    source_id: str
    name: str
    source_type: NotebookSourceType
    source_url: str | None = None


class NotebookChatMessage(StrictModel):
    message_id: str
    role: NotebookMessageRole
    content: str
    citations: list[NotebookCitation] = Field(default_factory=list)
    created_at: datetime


class NotebookChatResponse(StrictModel):
    answer: str
    citations: list[NotebookCitation] = Field(default_factory=list)
    messages: list[NotebookChatMessage]


class GroundedAnswer(StrictModel):
    answer: str = Field(min_length=1, max_length=8000)
    cited_source_ids: list[str] = Field(default_factory=list, max_length=12)
