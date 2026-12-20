from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_session
from app.models import MemoryItem, RecallEvent
from app.schemas.capture import (
    CaptureInput,
    CaptureResult,
    Consumption,
    MemoryDetail,
    MemoryView,
    Processing,
    RelatedMemoryView,
)
from app.schemas.recall import (
    DailyRecallResponse,
    FeedbackRequest,
    FeedbackResponse,
    RecallEventView,
    RecallSurface,
)
from app.schemas.search import SearchRequest, SearchResponse
from app.services.capture import capture, enqueue, latest_job
from app.services.graph import related_memories
from app.services.llm import (
    EmbeddingProvider,
    FakeEmbeddingProvider,
    FakeLLMProvider,
    LLMProvider,
    OpenAICompatibleEmbeddingProvider,
    OpenAICompatibleLLMProvider,
)
from app.services.recall import daily_recall
from app.services.recall.feedback import record_feedback
from app.services.search import EmbeddingUnavailable, search

router = APIRouter(prefix="/api/v1")
DB = Annotated[Session, Depends(get_session)]


@router.get("/health")
def health(session: DB, response: Response):
    try:
        session.execute(select(1))
    except SQLAlchemyError:
        response.status_code = 503
        return {"status": "unavailable", "database": "unavailable"}
    return {"status": "ok", "database": "ok"}


@router.post("/captures", status_code=202, responses={200: {"model": CaptureResult}})
def create_capture(data: CaptureInput, session: DB, response: Response) -> CaptureResult:
    with session.begin():
        result = capture(session, data)
    if result.deduplicated:
        response.status_code = 200
    return result


@router.get("/memories")
def list_memories(
    session: DB,
    consumption_status: Consumption | None = None,
    processing_status: Processing | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> list[MemoryView]:
    query = select(MemoryItem)
    if consumption_status is not None:
        query = query.where(MemoryItem.consumption_status == consumption_status)
    if processing_status is not None:
        query = query.where(MemoryItem.processing_status == processing_status)
    query = (
        query.order_by(MemoryItem.created_at.desc(), MemoryItem.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [MemoryView.model_validate(item) for item in session.scalars(query)]


@router.get("/memories/{memory_id}")
def get_memory(memory_id: UUID, session: DB) -> MemoryDetail:
    memory = session.get(MemoryItem, memory_id)
    if memory is None:
        raise HTTPException(404, "Memory not found")
    return MemoryDetail(
        **MemoryView.model_validate(memory).model_dump(),
        related_memories=related_memories(session, [memory_id])[memory_id],
        ingestion_job=latest_job(session, memory_id),
    )


@router.post("/memories/{memory_id}/retry", status_code=202)
def retry(memory_id: UUID, session: DB) -> dict[str, UUID]:
    with session.begin():
        memory = session.get(MemoryItem, memory_id, with_for_update=True)
        if memory is None:
            raise HTTPException(404, "Memory not found")
        if memory.processing_status != "failed":
            raise HTTPException(409, "Only failed memories can be retried")
        job = enqueue(session, memory)
        return {"memory_id": memory_id, "job_id": job.id}


@router.get("/memories/{memory_id}/edges")
def get_edges(memory_id: UUID, session: DB) -> list[RelatedMemoryView]:
    if session.get(MemoryItem, memory_id) is None:
        raise HTTPException(404, "Memory not found")
    return related_memories(session, [memory_id])[memory_id]


@lru_cache(maxsize=1)
def _real_embedder(
    base_url: str, key: SecretStr, model: str, dim: int, timeout: float
) -> OpenAICompatibleEmbeddingProvider:
    # Include all client settings in the cache key, including the shared timeout.
    return OpenAICompatibleEmbeddingProvider(dim=dim)


def get_embedding_provider() -> EmbeddingProvider:
    try:
        return (
            FakeEmbeddingProvider()
            if settings.use_fake_providers
            else _real_embedder(
                settings.embedding_base_url,
                settings.embedding_api_key,
                settings.embedding_model,
                settings.embedding_dim,
                settings.llm_timeout_seconds,
            )
        )
    except Exception:  # noqa: BLE001 - redact third-party provider failures
        raise HTTPException(503, "Embedding unavailable") from None


@router.post("/search")
def search_memories(
    data: SearchRequest,
    session: DB,
    provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
) -> SearchResponse:
    try:
        return search(session, data, provider)
    except EmbeddingUnavailable:
        raise HTTPException(503, "Embedding unavailable") from None


@lru_cache(maxsize=1)
def _real_llm(
    base_url: str, key: SecretStr, model: str, timeout: float
) -> OpenAICompatibleLLMProvider:
    return OpenAICompatibleLLMProvider()


def get_llm_provider() -> LLMProvider:
    if settings.use_fake_providers:
        return FakeLLMProvider()
    try:
        return _real_llm(
            settings.llm_base_url,
            settings.llm_api_key,
            settings.llm_model,
            settings.llm_timeout_seconds,
        )
    except Exception:  # noqa: BLE001 - redact provider errors
        raise HTTPException(503, "LLM unavailable") from None


@router.get("/recall/daily")
def get_daily(
    session: DB,
    provider: Annotated[LLMProvider, Depends(get_llm_provider)],
    limit: Annotated[int, Query(ge=1, le=10)] = 3,
    refresh: bool = False,
) -> DailyRecallResponse:
    return daily_recall(session, provider, limit=limit, refresh=refresh)


@router.get("/recall/events")
def list_events(
    session: DB,
    surface: RecallSurface | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> list[RecallEventView]:
    query = select(RecallEvent)
    if surface is not None:
        query = query.where(RecallEvent.surface == surface)
    query = (
        query.order_by(
            RecallEvent.shown_at.desc(), RecallEvent.rank_position, RecallEvent.id.desc()
        )
        .limit(limit)
        .offset(offset)
    )
    return [RecallEventView.model_validate(e) for e in session.scalars(query)]


@router.post("/memories/{memory_id}/feedback", status_code=201)
def post_feedback(memory_id: UUID, data: FeedbackRequest, session: DB) -> FeedbackResponse:
    return record_feedback(session, memory_id, data)
