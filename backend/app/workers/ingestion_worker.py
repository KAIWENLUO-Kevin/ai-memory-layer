import logging
import re
import time
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import IngestionJob, MemoryChunk, MemoryItem, RawCapture
from app.services.llm import (
    EmbeddingProvider,
    FakeEmbeddingProvider,
    FakeLLMProvider,
    LLMProvider,
    OpenAICompatibleEmbeddingProvider,
    OpenAICompatibleLLMProvider,
)

CHUNK_SIZE = 1000
logger = logging.getLogger(__name__)


def clean_text(raw: str) -> str:
    lines = "\n".join(line.rstrip() for line in raw.splitlines())
    return re.sub(r"\n{3,}", "\n\n", lines.strip())


def split_chunks(content: str) -> list[str]:
    return [
        paragraph[i : i + CHUNK_SIZE]
        for paragraph in content.split("\n\n")
        for i in range(0, len(paragraph), CHUNK_SIZE)
        if paragraph[i : i + CHUNK_SIZE].strip()
    ]


def write_chunks(session: Session, memory: MemoryItem, provider: EmbeddingProvider) -> None:
    session.execute(delete(MemoryChunk).where(MemoryChunk.memory_id == memory.id))
    texts = split_chunks(memory.cleaned_markdown)
    result = provider.embed_texts(texts)
    if result.dim != settings.embedding_dim:
        raise ValueError("Embedding dimension does not match database")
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
    job = session.scalar(
        select(IngestionJob)
        .where(
            IngestionJob.job_type == "understand",
            IngestionJob.status == "queued",
            IngestionJob.run_after <= func.statement_timestamp(),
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
    job.status = "running"
    memory.processing_status = "processing"
    stage = "cleaning"
    try:
        # Keep the claim lock until commit. A crash rolls back to queued.
        # A savepoint also undoes partially written AI fields and chunks on failure.
        with session.begin_nested():
            raw = session.get_one(RawCapture, memory.raw_capture_id)
            memory.cleaned_markdown = clean_text(raw.raw_content)
            stage = "understanding"
            result = llm_provider.understand_memory(
                memory.title, memory.cleaned_markdown, memory.user_intent
            )
            memory.ai_summary = result.summary
            memory.ai_key_points = result.key_points
            memory.ai_inferred_use_case = result.inferred_use_case
            memory.tags = result.tags
            stage = "embedding"
            write_chunks(session, memory, embedding_provider)
            stage = "storage"
            session.flush()
    except Exception as error:  # noqa: BLE001 - provider errors must enter bounded retry
        # Third-party exceptions can contain request bodies, keys and database values.
        category = "operation"
        if isinstance(error, SQLAlchemyError):
            category = "database"
        elif isinstance(error, ValueError):
            category = "invalid output"
        job.last_error = f"{stage}: {category} failed"
        job.attempts += 1
        if job.attempts < job.max_attempts:
            job.status = "queued"
            memory.processing_status = "pending"
            job.run_after = func.clock_timestamp() + timedelta(seconds=2 ** (job.attempts - 1))
        else:
            job.status = memory.processing_status = "failed"
    else:
        job.status = "succeeded"
        job.last_error = None
        memory.processing_status = "ready"
    session.commit()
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
