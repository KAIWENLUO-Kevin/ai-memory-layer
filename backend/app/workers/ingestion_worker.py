import logging
import re
import time
from datetime import timedelta

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import IngestionJob, MemoryChunk, MemoryItem, RawCapture
from app.services.llm import (
    EmbeddingProvider,
    EmbeddingResult,
    FakeEmbeddingProvider,
    FakeLLMProvider,
    LLMProvider,
    OpenAICompatibleEmbeddingProvider,
    OpenAICompatibleLLMProvider,
)

CHUNK_SIZE = 1000
LEASE_TIMEOUT = timedelta(minutes=5)
logger = logging.getLogger(__name__)


def clean_text(raw: str) -> str:
    lines = "\n".join(line.rstrip() for line in raw.splitlines())
    return re.sub(r"\n{3,}", "\n\n", lines.strip())


def split_chunks(content: str) -> list[str]:
    chunks: list[str] = []
    for paragraph in content.split("\n\n"):
        if not paragraph.strip():
            continue
        if chunks and len(chunks[-1]) + 2 + len(paragraph) <= CHUNK_SIZE:
            chunks[-1] += "\n\n" + paragraph
            continue
        for start in range(0, len(paragraph), CHUNK_SIZE):
            part = paragraph[start : start + CHUNK_SIZE]
            if part.strip():
                chunks.append(part)
    return chunks


def write_chunks(
    session: Session, memory: MemoryItem, texts: list[str], result: EmbeddingResult
) -> None:
    session.execute(delete(MemoryChunk).where(MemoryChunk.memory_id == memory.id))
    for index, (text, vector) in enumerate(zip(texts, result.vectors, strict=True)):
        session.add(
            MemoryChunk(
                memory_id=memory.id,
                chunk_index=index,
                chunk_text=text,
                embedding=vector,
                embedding_dim=result.dim,
                embedding_model=result.model_name,
                tsv=func.to_tsvector("simple", text),
            )
        )


def process_next_job(
    session: Session, llm_provider: LLMProvider, embedding_provider: EmbeddingProvider
) -> bool:
    """Consume at most one job and commit the dedicated worker session."""
    # Claim and copy the inputs before commit expires the ORM instances.
    now = func.statement_timestamp()
    job = session.scalar(
        select(IngestionJob)
        .where(
            IngestionJob.job_type == "understand",
            or_(
                and_(IngestionJob.status == "queued", IngestionJob.run_after <= now),
                and_(
                    IngestionJob.status == "running", IngestionJob.updated_at <= now - LEASE_TIMEOUT
                ),
            ),
        )
        .order_by(IngestionJob.run_after, IngestionJob.created_at, IngestionJob.id)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
        .limit(1)
    )
    if job is None:
        session.commit()
        return False
    memory = session.get_one(MemoryItem, job.memory_id, populate_existing=True)
    if job.status == "running":
        job.attempts += 1
        if job.attempts >= job.max_attempts:
            job.last_error = "worker: lease expired"
            job.status = memory.processing_status = "failed"
            session.commit()
            return True

    raw_content = session.get_one(RawCapture, memory.raw_capture_id).raw_content
    title, intent = memory.title, memory.user_intent
    job.status = "running"
    job.updated_at = func.clock_timestamp()
    memory.processing_status = "processing"
    session.flush()
    job_id, claimed_at = job.id, job.updated_at
    session.commit()

    # Both providers run without a transaction or checked-out connection.
    stage = "cleaning"
    failure = None
    try:
        cleaned = clean_text(raw_content)
        stage = "understanding"
        result = llm_provider.understand_memory(
            title, cleaned[: settings.llm_max_content_chars], intent
        )
        stage = "embedding"
        texts = split_chunks(cleaned)
        embeddings = embedding_provider.embed_texts(texts)
        if embeddings.dim != settings.embedding_dim or len(embeddings.vectors) != len(texts):
            raise ValueError("Invalid embedding dimensions or count")
    except Exception as error:  # noqa: BLE001 - provider errors must enter bounded retry
        # Third-party exceptions can include private text and credentials.
        category = "invalid output" if isinstance(error, ValueError) else "operation"
        failure = f"{stage}: {category} failed"

    # Recheck ownership under lock. A newer claim invalidates both success and failure.
    with session.begin():
        job = session.scalar(
            select(IngestionJob)
            .where(
                IngestionJob.id == job_id,
                IngestionJob.status == "running",
                IngestionJob.updated_at == claimed_at,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if job is None:
            return True
        memory = session.get_one(MemoryItem, job.memory_id, populate_existing=True)
        if failure is None:
            try:
                with session.begin_nested():
                    memory.cleaned_markdown = cleaned
                    memory.ai_summary = result.summary
                    memory.ai_key_points = result.key_points
                    memory.ai_inferred_use_case = result.inferred_use_case
                    memory.tags = result.tags
                    write_chunks(session, memory, texts, embeddings)
            except SQLAlchemyError:
                failure = "storage: database failed"

        job.last_error = failure
        if failure is None:
            job.status = "succeeded"
            memory.processing_status = "ready"
        else:
            job.attempts += 1
            if job.attempts < job.max_attempts:
                job.status = "queued"
                memory.processing_status = "pending"
                job.run_after = func.clock_timestamp() + timedelta(seconds=2 ** (job.attempts - 1))
            else:
                job.status = memory.processing_status = "failed"
    return True


def main() -> None:
    llm = FakeLLMProvider() if settings.use_fake_providers else OpenAICompatibleLLMProvider()
    embedder = (
        FakeEmbeddingProvider()
        if settings.use_fake_providers
        else OpenAICompatibleEmbeddingProvider()
    )
    while True:
        try:
            with SessionLocal() as session:
                if process_next_job(session, llm, embedder):
                    continue
        except SQLAlchemyError:
            logger.error("Database unavailable while processing ingestion queue")
        time.sleep(1)


if __name__ == "__main__":
    main()
