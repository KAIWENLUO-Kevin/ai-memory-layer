from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.models import MemoryItem
from app.schemas.capture import (
    CaptureInput,
    CaptureResult,
    Consumption,
    MemoryDetail,
    MemoryView,
    Processing,
)
from app.services.capture import capture, enqueue, latest_job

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
