from hashlib import sha256
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import IngestionJob, MemoryItem, RawCapture
from app.schemas.capture import CaptureInput, CaptureResult


def latest_job(
    session: Session, memory_id: UUID, job_type: str | None = "understand"
) -> IngestionJob | None:
    query = select(IngestionJob).where(IngestionJob.memory_id == memory_id)
    if job_type is not None:
        query = query.where(IngestionJob.job_type == job_type)
    return session.scalar(
        query.order_by(IngestionJob.created_at.desc(), IngestionJob.id.desc()).limit(1)
    )


def enqueue(session: Session, memory: MemoryItem) -> IngestionJob:
    memory.processing_status = "pending"
    job = IngestionJob(memory_id=memory.id)
    session.add(job)
    session.flush()
    return job


def capture(session: Session, data: CaptureInput) -> CaptureResult:
    digest = sha256(data.raw_content.encode())
    # Serialize equal bodies even before any candidate row exists. Archived copies
    # may coexist, so the full digest is checked again instead of being unique.
    lock_key = int.from_bytes(digest.digest()[:8], signed=True)
    session.execute(select(func.pg_advisory_xact_lock(lock_key)))
    memory = session.scalar(
        select(MemoryItem)
        .join(RawCapture)
        .where(
            RawCapture.content_hash == digest.hexdigest(),
            MemoryItem.consumption_status != "archived",
        )
        .with_for_update(of=MemoryItem)
        .limit(1)
    )
    if memory is not None:
        if not (memory.user_intent or "").strip() and (data.user_intent or "").strip():
            memory.user_intent = data.user_intent
        job = latest_job(session, memory.id)
        if job is None:
            raise RuntimeError("Missing ingestion job")
        return CaptureResult(memory_id=memory.id, job_id=job.id, deduplicated=True)

    raw = RawCapture(
        source_type=data.source_type,
        source_url=data.source_url,
        raw_title=data.raw_title,
        raw_content=data.raw_content,
        source_metadata=data.metadata,
        content_hash=digest.hexdigest(),
    )
    session.add(raw)
    session.flush()
    title = (data.raw_title or "").strip() or data.raw_content.strip().splitlines()[0].strip()[:120]
    memory = MemoryItem(
        raw_capture_id=raw.id,
        title=title,
        canonical_url=data.source_url,
        user_intent=data.user_intent,
    )
    session.add(memory)
    session.flush()
    job = enqueue(session, memory)
    return CaptureResult(memory_id=memory.id, job_id=job.id, deduplicated=False)
