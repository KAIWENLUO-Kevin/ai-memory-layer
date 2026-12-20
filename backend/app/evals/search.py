from statistics import fmean
from time import perf_counter

from sqlalchemy.orm import Session

from app.evals import metrics
from app.evals.corpus import build_corpus
from app.evals.isolation import isolated_schema
from app.evals.loader import MemoryCase, Query
from app.evals.understand import latency_stats
from app.schemas.search import SearchRequest
from app.services.llm import EmbeddingProvider, LLMProvider
from app.services.search import search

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
    with (
        isolated_schema() as conn,
        Session(conn, join_transaction_mode="create_savepoint") as session,
    ):
        ids = build_corpus(session, memories, llm, embedder, "search")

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
