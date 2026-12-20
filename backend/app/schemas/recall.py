from datetime import UTC, datetime, timedelta
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.schemas.capture import Consumption

RecallSurface = Literal["daily_home", "search", "context_sidebar"]
Action = Literal["open", "snooze", "done", "not_useful", "archive"]
MAX_SNOOZE_DAYS = 365


class RecallEvidenceSummary(BaseModel):
    memory_id: UUID
    title: str
    created_at: datetime


class RecallCardView(RecallEvidenceSummary):
    recall_event_id: UUID
    rank_position: int
    reason_text: str
    evidence_memory_ids: list[UUID]
    evidence_memories: list[RecallEvidenceSummary]
    shown_at: datetime
    score: float
    canonical_url: str | None
    user_intent: str | None
    ai_summary: str | None
    tags: list[str]
    consumption_status: Consumption
    next_review_at: datetime | None


class DailyRecallResponse(BaseModel):
    generated_at: datetime
    cached: bool
    total: int
    items: list[RecallCardView]


class RecallEventView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    memory_id: UUID
    surface: RecallSurface
    reason_text: str
    evidence_memory_ids: list[UUID]
    rank_position: int
    shown_at: datetime


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    action: Action
    recall_event_id: UUID | None = None
    snooze_days: int | None = Field(default=None, ge=1, le=MAX_SNOOZE_DAYS, strict=True)
    snooze_until: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_snooze(self) -> Self:
        supplied = self.model_fields_set & {"snooze_days", "snooze_until"}
        if supplied and self.action != "snooze":
            raise ValueError("Snooze parameters require snooze")
        if len(supplied) > 1:
            raise ValueError("Choose one snooze parameter")
        if self.snooze_until is not None:
            try:
                self.snooze_until = self.snooze_until.astimezone(UTC)
            except OverflowError as exc:
                raise ValueError("Snooze time is outside the UTC datetime range") from exc
            now = datetime.now(UTC)
            if not now < self.snooze_until <= now + timedelta(days=MAX_SNOOZE_DAYS):
                raise ValueError(f"Snooze must end within the next {MAX_SNOOZE_DAYS} days")
        return self


class FeedbackResponse(BaseModel):
    id: UUID
    memory_id: UUID
    recall_event_id: UUID | None
    action: Action
    snooze_until: datetime | None
    created_at: datetime
    consumption_status: Consumption
    next_review_at: datetime | None
    last_interacted_at: datetime
    resurface_score: float
