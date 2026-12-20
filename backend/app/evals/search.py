from statistics import fmean
from time import perf_counter, sleep

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.evals import metrics
from app.evals.isolation import isolated_schema
from app.evals.loader import MemoryCase, Query
from app.evals.understand import latency_stats
from app.models import IngestionJob, MemoryItem
from app.schemas.search import SearchRequest
from app.services.capture import capture
from app.services.llm import EmbeddingProvider, LLMProvider
from app.services.search import search
from app.workers.ingestion_worker import process_next_job

METRICS = ("recall_at_5", "mrr_at_5", "negative_rejection_rate")


def summarize(rows: list[dict]) -> dict:
    summary = {"count": len(rows), **latency_stats([r["latency_ms"] for r in rows])}
    for metric in METRICS:
        values = [r[metric] for r in rows if r[metric] is not None]
        summary[metric] = fmean(values) if values else None
    return summary


def evaluate(
    memories: list[MemoryCase], queries: list[Query], llm: LLMProvider, embedder: EmbeddingProvider
) -> dict:
    rows = []
    ids = {}
    with (
        isolated_schema() as conn,
        Session(conn, join_transaction_mode="create_savepoint") as session,
    ):
        for case in memories:
            captured = capture(session, case)
            mid = captured.memory_id
            # now() is constant inside the outer transaction. Preserve insertion
            # order for ties instead of letting random UUIDs decide the ranking.
            session.get_one(MemoryItem, mid).created_at = func.clock_timestamp()
            session.commit()
            if mid in ids:
                raise RuntimeError("Incomplete search corpus")
            while True:
                process_next_job(session, llm, embedder, job_type="understand")
                if session.get_one(MemoryItem, mid).processing_status == "ready":
                    break
                job = session.get_one(IngestionJob, captured.job_id)
                if job.status != "queued" or job.attempts >= job.max_attempts:
                    raise RuntimeError("Incomplete search corpus")
                # The outer evaluation transaction freezes now(), not clock_timestamp().
                wait = job.run_after - session.scalar(select(func.clock_timestamp()))
                session.commit()
                sleep(max(0.0, wait.total_seconds()))
            ids[mid] = case.case_id
            session.commit()

        for query in queries:
            request = SearchRequest(query=query.query, limit=5)
            start = perf_counter()
            hits = search(session, request, embedder).items
            latency = (perf_counter() - start) * 1000
            session.commit()
            expected = query.expected_memory_ids
            returned = [ids[h.memory_id] for h in hits]
            rows.append(
                {
                    "query_id": query.query_id,
                    "query_type": query.query_type,
                    "split": query.split,
                    "expected_memory_ids": expected,
                    "returned_memory_ids": returned,
                    "top_score": hits[0].score if hits else None,
                    "latency_ms": latency,
                    "recall_at_5": metrics.recall_at_k(expected, returned) if expected else None,
                    "mrr_at_5": metrics.mrr_at_k(expected, returned) if expected else None,
                    "negative_rejection_rate": None
                    if expected
                    else metrics.negative_rejection_rate(returned),
                }
            )

    def groups(field):
        return {
            key: summarize([r for r in rows if r[field] == key])
            for key in sorted({r[field] for r in rows})
        }

    return {
        "status": "completed",
        "corpus_count": len(ids),
        "cases": rows,
        "summary": summarize(rows),
        "by_split": groups("split"),
        "by_query_type": groups("query_type"),
    }
