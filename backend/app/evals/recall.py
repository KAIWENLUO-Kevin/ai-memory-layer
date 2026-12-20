"""Replay each recall scenario in its own savepoint over the same ready corpus."""

from datetime import timedelta
from statistics import fmean
from time import perf_counter
from uuid import UUID

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.evals import metrics
from app.evals.corpus import build_corpus
from app.evals.isolation import isolated_schema
from app.evals.loader import MemoryCase, Scenario
from app.evals.understand import latency_stats
from app.models import FeedbackAction, IngestionJob, MemoryItem
from app.services.llm import EmbeddingProvider, LLMProvider
from app.services.recall import daily_recall

GUARDRAILS = {
    "evidence_grounding_rate": "Evidence outside the scenario allowlist",
    "forbidden_exclusion_rate": "Forbidden memory in the top three",
}


def _replay(session: Session, scenario: Scenario, ids: dict[UUID, str]):
    now = scenario.now_iso
    active = set(scenario.recent_memory_ids) | {s.memory_id for s in scenario.memory_states}
    by_case = {case: mid for mid, case in ids.items() if case in active}
    session.execute(delete(IngestionJob))
    session.execute(delete(MemoryItem).where(MemoryItem.id.not_in(list(by_case.values()))))
    for key in scenario.recent_memory_ids:
        m = session.get_one(MemoryItem, by_case[key])
        m.created_at = now - timedelta(days=1)
        m.consumption_status = "inbox"
    for state in scenario.memory_states:
        m = session.get_one(MemoryItem, by_case[state.memory_id])
        m.created_at = now - timedelta(days=state.age_days)
        m.consumption_status = state.consumption_status
        if not state.has_user_intent:
            m.user_intent = None
        m.next_review_at = state.next_review_at
        for days, action in enumerate(reversed(state.recent_feedback), 1):
            m.last_interacted_at = m.last_interacted_at or now - timedelta(days=days)
            session.add(
                FeedbackAction(
                    memory_id=m.id,
                    action=action,
                    created_at=now - timedelta(days=days),
                    snooze_until=(m.next_review_at or now + timedelta(days=3))
                    if action == "snooze"
                    else None,
                )
            )


def _case(session: Session, scenario: Scenario, ids: dict[UUID, str], llm: LLMProvider) -> dict:
    with session.begin():
        _replay(session, scenario, ids)
    start = perf_counter()
    cards = daily_recall(session, llm, now=scenario.now_iso, limit=3, refresh=True).items
    latency = (perf_counter() - start) * 1000
    returned = [ids[c.memory_id] for c in cards]
    by_memory = {
        ids[c.memory_id]: [ids.get(i, str(i)) for i in c.evidence_memory_ids] for c in cards
    }
    evidence = sorted({ids.get(i, str(i)) for c in cards for i in c.evidence_memory_ids})
    guards = {
        "evidence_grounding_rate": metrics.evidence_grounding_rate(
            scenario.allowed_evidence_ids, evidence
        ),
        "forbidden_exclusion_rate": metrics.forbidden_exclusion_rate(
            scenario.forbidden_memory_ids, returned
        ),
    }
    failure = next((key for key in GUARDRAILS if guards[key] != 1), None)
    return {
        "scenario_id": scenario.scenario_id,
        "split": scenario.split,
        "latency_ms": latency,
        "returned_memory_ids": returned,
        "evidence_memory_ids": evidence,
        "evidence_by_memory": by_memory,
        "expected_top3_any_of": scenario.expected_top3_any_of,
        **guards,
        "top3_hit_rate": metrics.top3_hit_rate(scenario.expected_top3_any_of, returned),
        "first_error": {"guardrail": failure, "reason": GUARDRAILS[failure]} if failure else None,
    }


def summarize(rows: list[dict]) -> dict:
    rates = {k: fmean(r[k] for r in rows) for k in GUARDRAILS}
    return {
        "count": len(rows),
        **rates,
        "guardrails_passed": all(v == 1 for v in rates.values()),
        "top3_hit_rate": fmean(r["top3_hit_rate"] for r in rows),
        **latency_stats([r["latency_ms"] for r in rows]),
    }


def evaluate(
    memories: list[MemoryCase],
    scenarios: list[Scenario],
    llm: LLMProvider,
    embedder: EmbeddingProvider,
) -> dict:
    referenced = set().union(*(s.references() for s in scenarios))
    corpus = [case for case in memories if case.case_id in referenced]
    rows = []
    with isolated_schema() as conn:
        with Session(conn, join_transaction_mode="create_savepoint") as session:
            ids = build_corpus(session, corpus, llm, embedder, "recall")
        for scenario in scenarios:
            with conn.begin_nested() as scope:
                with Session(conn, join_transaction_mode="create_savepoint") as session:
                    rows.append(_case(session, scenario, ids, llm))
                scope.rollback()
    return {
        "status": "completed",
        "corpus_count": len(ids),
        "cases": rows,
        "summary": summarize(rows),
        "by_split": {
            split: summarize([r for r in rows if r["split"] == split])
            for split in sorted({r["split"] for r in rows})
        },
    }
