"""Daily recall uses short read and write transactions around detached LLM inputs."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, defer

from app.models import MemoryItem, RecallEvent
from app.schemas.recall import DailyRecallResponse, RecallCardView, RecallEvidenceSummary
from app.services.llm import UUID_LITERAL, LLMProvider, RecallReasonResult, recall_template
from app.services.recall.ranking import Candidate, can_cite, eligible, rank


def _reason(llm: LLMProvider, c: Candidate, now: datetime) -> RecallReasonResult:
    allowed = {e.memory_id for e in c.evidence}
    try:
        output = llm.generate_recall_reason(
            c.target.model_copy(deep=True), [e.model_copy() for e in c.evidence], now.isoformat()
        )
        result = RecallReasonResult.model_validate(output, strict=True)
        mentioned = {UUID(s) for s in UUID_LITERAL.findall(result.reason_text)}
        if set(result.evidence_memory_ids) <= allowed and mentioned <= allowed | {
            c.target.memory_id
        }:
            result.evidence_memory_ids = list(dict.fromkeys(result.evidence_memory_ids))
            return result
    except Exception:  # noqa: BLE001 - never expose third-party errors
        return recall_template(c.target, c.evidence)
    return recall_template(c.target, c.evidence)


def _response(session: Session, rows, shown_at: datetime, cached: bool) -> DailyRecallResponse:
    ids = {i for event, _ in rows for i in event.evidence_memory_ids}
    evidence = (
        {
            mid: RecallEvidenceSummary(memory_id=mid, title=title, created_at=created)
            for mid, title, created in session.execute(
                select(MemoryItem.id, MemoryItem.title, MemoryItem.created_at).where(
                    MemoryItem.id.in_(ids)
                )
            )
        }
        if ids
        else {}
    )
    cards = [
        RecallCardView(
            recall_event_id=e.id,
            rank_position=e.rank_position,
            reason_text=e.reason_text,
            evidence_memory_ids=e.evidence_memory_ids,
            evidence_memories=[evidence[i] for i in e.evidence_memory_ids if i in evidence],
            shown_at=e.shown_at,
            score=m.resurface_score,
            memory_id=m.id,
            title=m.title,
            canonical_url=m.canonical_url,
            user_intent=m.user_intent,
            ai_summary=m.ai_summary,
            tags=m.tags,
            consumption_status=m.consumption_status,
            created_at=m.created_at,
            next_review_at=m.next_review_at,
        )
        for e, m in rows
    ]
    return DailyRecallResponse(generated_at=shown_at, cached=cached, total=len(cards), items=cards)


def _latest(session: Session, now: datetime):
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return session.scalar(
        select(func.max(RecallEvent.shown_at)).where(
            RecallEvent.surface == "daily_home",
            RecallEvent.shown_at >= start,
            RecallEvent.shown_at < start + timedelta(days=1),
        )
    )


def _cached(session: Session, shown: datetime, now: datetime, limit: int) -> DailyRecallResponse:
    # Match the ranker's cooldown baseline for done memories without interaction history.
    last_activity = func.coalesce(MemoryItem.last_interacted_at, MemoryItem.created_at)
    done_due = and_(
        last_activity <= now - timedelta(days=30),
        or_(MemoryItem.next_review_at.is_(None), MemoryItem.next_review_at <= now),
        or_(MemoryItem.last_interacted_at.is_(None), MemoryItem.last_interacted_at < shown),
    )
    rows = session.execute(
        select(RecallEvent, MemoryItem)
        .join(MemoryItem)
        .options(defer(MemoryItem.cleaned_markdown))
        .where(
            RecallEvent.surface == "daily_home",
            RecallEvent.shown_at == shown,
            eligible(now),
            or_(MemoryItem.consumption_status != "done", done_due),
        )
        .order_by(RecallEvent.rank_position)
        .limit(limit)
    ).all()
    return _response(session, rows, shown, True)


def daily_recall(
    session: Session,
    llm: LLMProvider,
    *,
    now: datetime | None = None,
    limit: int = 3,
    refresh: bool = False,
) -> DailyRecallResponse:
    now = now.astimezone(UTC) if now else datetime.now(UTC)
    with session.begin():
        if not refresh and (shown := _latest(session, now)):
            return _cached(session, shown, now, limit)
        candidates = rank(session, now, limit)
    if not candidates:
        return DailyRecallResponse(generated_at=now, cached=False, total=0, items=[])

    reasons = [_reason(llm, c, now) for c in candidates]
    with session.begin():
        # Serialize publication only. Concurrent first reads can race to compute a
        # batch, but the loser reuses the published batch, never writing duplicates.
        session.execute(select(func.pg_advisory_xact_lock(4004, now.date().toordinal())))
        latest = _latest(session, now)
        if latest and not refresh:
            return _cached(session, latest, now, limit)
        shown = max(now, latest + timedelta(microseconds=1)) if latest else now
        ids = {c.target.memory_id for c in candidates} | {
            e.memory_id for c in candidates for e in c.evidence
        }
        locked = {
            m.id: m
            for m in session.scalars(
                select(MemoryItem)
                .options(defer(MemoryItem.cleaned_markdown))
                .where(
                    MemoryItem.id.in_(ids),
                    MemoryItem.processing_status == "ready",
                    MemoryItem.consumption_status != "archived",
                )
                .order_by(MemoryItem.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        }
        rows = []
        for c, reason in zip(candidates, reasons, strict=True):
            m = locked.get(c.target.memory_id)
            if (
                m is None
                or m.consumption_status != c.target.consumption_status
                or m.last_interacted_at != c.last_interacted_at
                or (
                    m.consumption_status == "snoozed"
                    and (not m.next_review_at or m.next_review_at > now)
                )
                or any(
                    e.memory_id not in locked or not can_cite(locked[e.memory_id], now)
                    for e in c.evidence
                )
            ):
                continue
            m.resurface_score = c.score
            event = RecallEvent(
                memory_id=m.id,
                surface="daily_home",
                reason_text=reason.reason_text,
                evidence_memory_ids=reason.evidence_memory_ids,
                rank_position=len(rows) + 1,
                shown_at=shown,
            )
            session.add(event)
            rows.append((event, m))
        session.flush()
        return _response(session, rows, shown, False)
