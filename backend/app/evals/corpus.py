"""Build one isolated retrieval corpus using the normal ingestion worker."""

from collections.abc import Callable
from time import sleep
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.evals.loader import MemoryCase
from app.models import IngestionJob, MemoryItem
from app.services.capture import capture
from app.services.llm import EmbeddingProvider, LLMProvider
from app.workers.ingestion_worker import process_next_job


def process_with_retry(
    session: Session, job_id: UUID, process: Callable[[], bool], *, measure_output: bool = False
) -> bool:
    # The eval transaction freezes now(). Use the DB wall clock like the worker.
    attempts = 0
    while process():
        with session.begin():
            job = session.get_one(IngestionJob, job_id)
            if job.status != "queued":
                return job.status == "succeeded"
            if job.attempts <= attempts or job.attempts >= job.max_attempts:
                return False
            # Understand scores invalid model output as a failure on that case.
            # Corpus construction only needs a ready item and retries all queued jobs.
            if measure_output and "invalid output" in (job.last_error or ""):
                return False
            attempts = job.attempts
            wait = job.run_after - session.scalar(select(func.clock_timestamp()))
        sleep(max(0.0, wait.total_seconds()))
    return False


def build_corpus(
    session: Session,
    memories: list[MemoryCase],
    llm: LLMProvider,
    embedder: EmbeddingProvider,
    suite: str,
) -> dict[UUID, str]:
    ids = {}

    def process():
        return process_next_job(session, llm, embedder, job_type="understand")

    for case in memories:
        with session.begin():
            captured = capture(session, case)
            mid = captured.memory_id
            # Preserve insertion order for ties in search. Recall replays its own dates.
            session.get_one(MemoryItem, mid).created_at = func.clock_timestamp()
        if mid in ids or not process_with_retry(session, captured.job_id, process):
            raise RuntimeError(f"Incomplete {suite} corpus")
        with session.begin():
            if session.get_one(MemoryItem, mid).processing_status != "ready":
                raise RuntimeError(f"Incomplete {suite} corpus")
        ids[mid] = case.case_id
    return ids
