from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import FeedbackAction, MemoryItem, RecallEvent
from app.schemas.recall import MAX_SNOOZE_DAYS, FeedbackRequest, FeedbackResponse
from app.services.recall.ranking import feedback_score


def record_feedback(session: Session, memory_id: UUID, data: FeedbackRequest) -> FeedbackResponse:
    with session.begin():
        item = session.get(MemoryItem, memory_id, with_for_update=True, populate_existing=True)
        if item is None:
            raise HTTPException(404, "Memory not found")
        if data.recall_event_id:
            event = session.get(RecallEvent, data.recall_event_id)
            if event is None:
                raise HTTPException(404, "Recall event not found")
            if event.memory_id != memory_id:
                raise HTTPException(422, "Recall event belongs to a different memory")
        now = datetime.now(UTC)
        until = None
        if data.action == "snooze":
            until = data.snooze_until or now + timedelta(days=data.snooze_days or 3)
            if not now < until <= now + timedelta(days=MAX_SNOOZE_DAYS):
                raise HTTPException(422, f"Snooze must end within the next {MAX_SNOOZE_DAYS} days")
            item.consumption_status = "snoozed"
            item.next_review_at = until
        elif data.action == "open" and item.consumption_status == "snoozed":
            item.consumption_status = "inbox"
            item.next_review_at = None
        elif data.action == "done":
            item.consumption_status = "done"
            item.next_review_at = now + timedelta(days=30)
        elif data.action == "archive":
            item.consumption_status = "archived"
            item.next_review_at = None
        item.last_interacted_at = now
        action = FeedbackAction(
            memory_id=memory_id,
            recall_event_id=data.recall_event_id,
            action=data.action,
            snooze_until=until,
            created_at=now,
        )
        session.add(action)
        session.flush()
        item.resurface_score = feedback_score(session, item, now)
        return FeedbackResponse(
            id=action.id,
            memory_id=memory_id,
            recall_event_id=data.recall_event_id,
            action=data.action,
            snooze_until=until,
            created_at=now,
            consumption_status=item.consumption_status,
            next_review_at=item.next_review_at,
            last_interacted_at=now,
            resurface_score=item.resurface_score,
        )
