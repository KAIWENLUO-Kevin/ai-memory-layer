from datetime import datetime
from typing import Any, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

Consumption = Literal["inbox", "snoozed", "done", "archived"]
Processing = Literal["pending", "processing", "ready", "failed"]


def _reject_nul(value: Any) -> None:
    if isinstance(value, str) and "\x00" in value:
        raise ValueError("NUL characters are not supported")
    if isinstance(value, dict):
        for key, item in value.items():
            _reject_nul(key)
            _reject_nul(item)
    elif isinstance(value, list):
        for item in value:
            _reject_nul(item)


class CaptureInput(BaseModel):
    source_type: Literal["chrome_ext", "web_url", "web_note", "file_import"]
    source_url: str | None = Field(default=None, max_length=2048)
    raw_title: str | None = Field(default=None, max_length=512)
    raw_content: str = Field(max_length=500_000)
    user_intent: str | None = Field(default=None, max_length=2000)
    metadata: dict[str, Any] | None = None

    @field_validator("*")
    @classmethod
    def no_nul(cls, value: Any) -> Any:
        _reject_nul(value)
        return value

    @field_validator("source_url")
    @classmethod
    def http_url(cls, value: str | None) -> str | None:
        if value is not None:
            # Require an explicit authority before HttpUrl can normalize missing slashes.
            if not urlsplit(value).hostname:
                raise ValueError("URL must include a host")
            HttpUrl(value)
        return value

    @field_validator("raw_content")
    @classmethod
    def non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Content cannot be blank")
        return value


class CaptureResult(BaseModel):
    memory_id: UUID
    job_id: UUID
    deduplicated: bool


class MemoryView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    raw_capture_id: UUID
    title: str
    canonical_url: str | None
    cleaned_markdown: str
    user_intent: str | None
    ai_summary: str | None
    ai_key_points: list[str] | None
    ai_inferred_use_case: str | None
    tags: list[str]
    processing_status: Processing
    consumption_status: Consumption
    resurface_score: float
    next_review_at: datetime | None
    last_interacted_at: datetime | None
    created_at: datetime
    updated_at: datetime


class JobView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    memory_id: UUID
    job_type: str
    status: str
    attempts: int
    max_attempts: int
    last_error: str | None
    run_after: datetime
    created_at: datetime
    updated_at: datetime


class RelatedMemoryView(BaseModel):
    memory_id: UUID
    title: str
    canonical_url: str | None
    ai_summary: str | None
    direction: Literal["outgoing", "incoming"]
    relation_type: str
    strength: float
    reason: str
    created_at: datetime


class MemoryDetail(MemoryView):
    related_memories: list[RelatedMemoryView]
    ingestion_job: JobView | None
