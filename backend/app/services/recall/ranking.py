"""Deterministic ranking and input snapshots for the transaction-free provider stage."""

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, aliased, with_expression

from app.core.config import settings
from app.models import FeedbackAction, MemoryChunk, MemoryEdge, MemoryItem
from app.services.llm import RecallEvidenceItem, RecallReasonTarget


@dataclass
class Candidate:
    target: RecallReasonTarget
    evidence: list[RecallEvidenceItem]
    score: float
    created_at: datetime
    last_interacted_at: datetime | None


def eligible(now: datetime):
    return and_(
        MemoryItem.processing_status == "ready",
        MemoryItem.consumption_status != "archived",
        or_(MemoryItem.consumption_status != "snoozed", MemoryItem.next_review_at <= now),
    )


def can_cite(item: MemoryItem, now: datetime) -> bool:
    return item.consumption_status == "inbox" or (
        item.consumption_status == "snoozed"
        and item.next_review_at is not None
        and item.next_review_at <= now
    )


def _terms(item: MemoryItem) -> set[str]:
    text = f"{item.title} {item.cleaned_markdown[:4096]}".casefold()
    words = set(re.findall(r"[a-z][a-z0-9_]{2,}", text)) - {
        "always",
        "only",
        "and",
        "the",
        "for",
        "with",
        "from",
        "that",
        "are",
        "this",
        "you",
        "your",
        "can",
        "not",
        "http",
        "https",
        "com",
    }
    words.update(re.findall(r"(?=([一-鿿]{2}))", text))
    return words - {"可以", "上的", "一个", "我们", "通过", "这个", "以及", "记录", "实测"}


def _signals(session: Session, ids: list[UUID], anchors: list[UUID]):
    # Compare only vectors from the same model. Filter NaN before taking max
    # (Postgres sorts NaN above finite floats).
    other = aliased(MemoryChunk)
    similarity = 1 - MemoryChunk.embedding.cosine_distance(other.embedding)
    pairs = session.execute(
        select(
            MemoryChunk.memory_id,
            other.memory_id,
            MemoryChunk.embedding_model,
            func.max(similarity),
        )
        .join(
            other,
            and_(
                MemoryChunk.embedding_model == other.embedding_model,
                MemoryChunk.memory_id != other.memory_id,
            ),
        )
        .where(
            MemoryChunk.memory_id.in_(ids),
            other.memory_id.in_(anchors),
            similarity <= 1,
            similarity > settings.recall_min_dense_similarity,
        )
        .group_by(MemoryChunk.memory_id, other.memory_id, MemoryChunk.embedding_model)
    )
    dense = defaultdict(float)
    for mid, aid, model, value in pairs:
        # Hash vectors have no semantic signal beyond identical inputs.
        if math.isfinite(value) and (model != "fake-v1" or value >= 0.999999):
            dense[mid, aid] = max(dense[mid, aid], value)
    edges = {}
    for edge in session.scalars(
        select(MemoryEdge).where(
            or_(
                and_(
                    MemoryEdge.source_memory_id.in_(ids), MemoryEdge.target_memory_id.in_(anchors)
                ),
                and_(
                    MemoryEdge.target_memory_id.in_(ids), MemoryEdge.source_memory_id.in_(anchors)
                ),
            ),
            MemoryEdge.strength >= settings.link_min_strength,
        )
    ):
        edges[edge.source_memory_id, edge.target_memory_id] = edges[
            edge.target_memory_id, edge.source_memory_id
        ] = edge
    return dense, edges


def _affinities(session: Session, items: list[MemoryItem], now: datetime):
    anchors = session.scalars(
        select(MemoryItem)
        .options(_excerpt())
        .where(
            MemoryItem.processing_status == "ready",
            MemoryItem.consumption_status != "archived",
            MemoryItem.created_at.between(
                now - timedelta(days=settings.recall_recent_window_days), now
            ),
        )
    ).all()
    if not anchors:
        return {}
    dense, edges = _signals(session, [m.id for m in items], [a.id for a in anchors])
    terms = {a.id: _terms(a) for a in anchors}
    result = {}
    for m in items:
        words = _terms(m)
        matches = []
        for a in anchors:
            if a.id == m.id:
                continue
            edge = edges.get((m.id, a.id))
            shared = words & terms[a.id]
            # A single long identifier is meaningful. Require corroboration for bigrams.
            lexical = min(1.0, 0.2 * len(shared) + 0.3 * sum(len(w) >= 5 for w in shared))
            if lexical < 0.4:
                lexical = 0.0
            value = max(dense.get((m.id, a.id), 0), edge.strength if edge else 0, lexical)
            if value:
                hint = edge.relation_type if edge else ("共同词项" if lexical else "语义相似")
                matches.append((value, a.created_at, a.id, hint, a))
        matches.sort(reverse=True)
        # Recent history informs affinity, but only citing
        # a still-actionable anchor respects done and snooze feedback.
        citations = [match for match in matches if can_cite(match[-1], now)]
        evidence = [
            RecallEvidenceItem(
                memory_id=a.id,
                title=a.title[:512],
                user_intent=a.user_intent,
                age_days=(now - a.created_at).days,
                relation_hint=hint,
            )
            for _, _, _, hint, a in citations[:2]
        ]
        result[m.id] = (matches[0][0] if matches else 0.0, evidence)
    return result


def _excerpt():
    return with_expression(
        MemoryItem.cleaned_markdown, func.left(MemoryItem.cleaned_markdown, 4096)
    )


def _score(item: MemoryItem, now: datetime, affinity: float, actions: Counter) -> float:
    age = max(0, (now - (item.last_interacted_at or item.created_at)).total_seconds() / 86400)
    curve = min(1.0, age / 10) * math.exp(-max(0, age - 30) / 60)
    intent = bool((item.user_intent or "").strip())
    score = 0.35 * affinity + 0.25 * curve + 0.20 * intent + 0.20 * 0.5
    if item.consumption_status == "snoozed":
        if item.next_review_at is None or item.next_review_at > now:
            return 0.0
        score += 1.0
    elif item.consumption_status == "done" and (
        age < 30 or (item.next_review_at and item.next_review_at > now)
    ):
        score -= 0.85
    elif item.consumption_status == "inbox" and actions["open"]:
        score += 0.08
    elif item.consumption_status == "archived":
        return 0.0
    return max(0.0, score - 0.45 * actions["not_useful"])


def _scored(session: Session, items: list[MemoryItem], now: datetime):
    if not items:
        return
    links = _affinities(session, items, now)
    counts = defaultdict(Counter)
    for mid, action, n in session.execute(
        select(FeedbackAction.memory_id, FeedbackAction.action, func.count())
        .where(
            FeedbackAction.memory_id.in_([m.id for m in items]),
            FeedbackAction.created_at.between(now - timedelta(days=60), now),
            FeedbackAction.action.in_(["open", "not_useful"]),
        )
        .group_by(FeedbackAction.memory_id, FeedbackAction.action)
    ):
        counts[mid][action] = n
    for item in items:
        affinity, evidence = links.get(item.id, (0.0, []))
        yield item, _score(item, now, affinity, counts[item.id]), evidence


def feedback_score(session: Session, item: MemoryItem, now: datetime) -> float:
    if item.consumption_status in ("archived", "snoozed") or item.processing_status != "ready":
        return 0.0
    return next(_scored(session, [item], now))[1]


def rank(session: Session, now: datetime, limit: int) -> list[Candidate]:
    items = session.scalars(
        select(MemoryItem)
        .options(_excerpt())
        .where(
            eligible(now),
            or_(
                MemoryItem.consumption_status == "snoozed",
                MemoryItem.created_at <= now - timedelta(days=settings.recall_min_age_days),
            ),
        )
    ).all()
    ranked = []
    for m, score, evidence in _scored(session, items, now):
        if score < settings.recall_min_score:
            continue
        target = RecallReasonTarget(
            memory_id=m.id,
            title=m.title[:512],
            user_intent=m.user_intent,
            ai_summary=(m.ai_summary or "")[: settings.llm_max_content_chars] or None,
            tags=m.tags,
            age_days=(now - m.created_at).days,
            consumption_status=m.consumption_status,
            due_snooze=m.consumption_status == "snoozed",
        )
        ranked.append(Candidate(target, evidence, score, m.created_at, m.last_interacted_at))
    ranked.sort(key=lambda c: (c.score, c.created_at, c.target.memory_id), reverse=True)
    return ranked[:limit]
