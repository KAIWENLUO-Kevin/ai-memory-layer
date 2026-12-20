from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.capture import Consumption, RelatedMemoryView, _reject_nul


class SearchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=10, ge=1, le=50, strict=True)
    consumption_status: list[Consumption] | None = None
    tags: list[str] | None = None

    @field_validator("query", "tags")
    @classmethod
    def no_nul(cls, value):
        _reject_nul(value)
        return value


class SearchHit(BaseModel):
    memory_id: UUID
    title: str
    canonical_url: str | None
    user_intent: str | None
    ai_summary: str | None
    tags: list[str]
    consumption_status: Consumption
    created_at: datetime
    score: float
    dense_score: float | None
    sparse_score: float | None
    match_sources: list[Literal["dense", "sparse"]]
    matched_snippet: str = Field(max_length=300)
    matched_chunk_index: int | None
    related_memories: list[RelatedMemoryView]


class SearchResponse(BaseModel):
    query: str
    total: int
    items: list[SearchHit]
