from datetime import datetime
from typing import Annotated, Any, ClassVar
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.config import settings

PrimaryKey = Annotated[UUID, mapped_column(primary_key=True, default=uuid4)]
Timestamp = Annotated[datetime, mapped_column(DateTime(timezone=True))]
Created = Annotated[datetime, mapped_column(DateTime(timezone=True), server_default=func.now())]
Updated = Annotated[
    datetime, mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
]


class Base(DeclarativeBase):
    type_annotation_map: ClassVar = {str: Text}


class RawCapture(Base):
    __tablename__ = "raw_captures"

    id: Mapped[PrimaryKey]
    source_type: Mapped[str] = mapped_column(String(32))
    source_url: Mapped[str | None]
    raw_title: Mapped[str | None]
    raw_content: Mapped[str]
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    captured_at: Mapped[Created]
    source_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB)


class MemoryItem(Base):
    __tablename__ = "memory_items"
    __table_args__ = (
        Index(
            "ix_memory_items_recall_candidates",
            "processing_status",
            "consumption_status",
            "next_review_at",
            "created_at",
        ),
        Index(
            "ix_memory_items_summary_trgm",
            "ai_summary",
            postgresql_using="gin",
            postgresql_ops={"ai_summary": "gin_trgm_ops"},
        ),
        Index(
            "ix_memory_items_intent_trgm",
            "user_intent",
            postgresql_using="gin",
            postgresql_ops={"user_intent": "gin_trgm_ops"},
        ),
        Index(
            "ix_memory_items_title_trgm",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
        ),
        CheckConstraint("processing_status IN ('pending','processing','ready','failed')"),
        CheckConstraint("consumption_status IN ('inbox','snoozed','done','archived')"),
    )

    id: Mapped[PrimaryKey]
    raw_capture_id: Mapped[UUID] = mapped_column(ForeignKey("raw_captures.id"), index=True)
    title: Mapped[str]
    canonical_url: Mapped[str | None]
    cleaned_markdown: Mapped[str] = mapped_column(server_default="")
    user_intent: Mapped[str | None]
    ai_summary: Mapped[str | None]
    ai_key_points: Mapped[list[str] | None] = mapped_column(JSONB)
    ai_inferred_use_case: Mapped[str | None]
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    processing_status: Mapped[str] = mapped_column(String(24), server_default="pending")
    consumption_status: Mapped[str] = mapped_column(String(24), server_default="inbox")
    resurface_score: Mapped[float] = mapped_column(Double, server_default="0")
    next_review_at: Mapped[Timestamp | None]
    last_interacted_at: Mapped[Timestamp | None]
    created_at: Mapped[Created] = mapped_column(index=True)
    updated_at: Mapped[Updated]


class MemoryChunk(Base):
    __tablename__ = "memory_chunks"
    __table_args__ = (
        Index(
            "ix_memory_chunks_chunk_text_trgm",
            "chunk_text",
            postgresql_using="gin",
            postgresql_ops={"chunk_text": "gin_trgm_ops"},
        ),
        UniqueConstraint("memory_id", "chunk_index"),
        Index("ix_memory_chunks_tsv", "tsv", postgresql_using="gin"),
        CheckConstraint("embedding_dim = vector_dims(embedding)"),
    )

    id: Mapped[PrimaryKey]
    memory_id: Mapped[UUID] = mapped_column(ForeignKey("memory_items.id", ondelete="CASCADE"))
    chunk_index: Mapped[int]
    chunk_text: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector(settings.embedding_dim))
    embedding_model: Mapped[str] = mapped_column(String(128))
    embedding_dim: Mapped[int]
    tsv: Mapped[str] = mapped_column(TSVECTOR)


if settings.embedding_dim <= 2000:
    Index(
        "ix_memory_chunks_embedding_hnsw",
        MemoryChunk.embedding,
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


class MemoryEdge(Base):
    __tablename__ = "memory_edges"
    __table_args__ = (
        CheckConstraint("strength BETWEEN 0 AND 1"),
        CheckConstraint("source_memory_id <> target_memory_id", name="ck_edge_distinct"),
        CheckConstraint(
            "relation_type IN ('related_topic','same_project','follow_up','contradicts')",
            name="ck_edge_relation",
        ),
    )

    id: Mapped[PrimaryKey]
    source_memory_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_items.id", ondelete="CASCADE"), index=True
    )
    target_memory_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_items.id", ondelete="CASCADE"), index=True
    )
    relation_type: Mapped[str] = mapped_column(String(32))
    strength: Mapped[float] = mapped_column(Double)
    reason: Mapped[str]
    created_at: Mapped[Created]


EDGE_PAIR = (
    func.least(MemoryEdge.source_memory_id, MemoryEdge.target_memory_id),
    func.greatest(MemoryEdge.source_memory_id, MemoryEdge.target_memory_id),
)
Index("uq_memory_edges_pair", *EDGE_PAIR, unique=True)


class RecallEvent(Base):
    __tablename__ = "recall_events"
    __table_args__ = (
        Index("ix_recall_events_surface_shown", "surface", "shown_at"),
        CheckConstraint(
            "surface IN ('daily_home','search','context_sidebar')", name="ck_recall_surface"
        ),
        CheckConstraint("rank_position >= 1", name="ck_recall_rank_positive"),
    )

    id: Mapped[PrimaryKey]
    memory_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_items.id", ondelete="CASCADE"), index=True
    )
    surface: Mapped[str] = mapped_column(String(32))
    reason_text: Mapped[str]
    evidence_memory_ids: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid))
    rank_position: Mapped[int]
    shown_at: Mapped[Created]


class FeedbackAction(Base):
    __tablename__ = "feedback_actions"
    __table_args__ = (
        Index("ix_feedback_actions_memory_created", "memory_id", "created_at"),
        CheckConstraint(
            "action IN ('open','snooze','done','not_useful','archive')", name="ck_feedback_action"
        ),
        CheckConstraint(
            "(action = 'snooze' AND snooze_until IS NOT NULL) OR (action <> 'snooze' AND snooze_until IS NULL)",
            name="ck_feedback_snooze_until",
        ),
    )

    id: Mapped[PrimaryKey]
    memory_id: Mapped[UUID] = mapped_column(
        ForeignKey("memory_items.id", ondelete="CASCADE"), index=True
    )
    recall_event_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("recall_events.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(32))
    snooze_until: Mapped[Timestamp | None]
    created_at: Mapped[Created]


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        CheckConstraint("job_type IN ('understand','embed','link')", name="ck_job_type"),
        Index(
            "uq_jobs_active_per_memory_type",
            "memory_id",
            "job_type",
            unique=True,
            postgresql_where=text("status IN ('queued','running')"),
        ),
        Index("ix_jobs_due", "job_type", "status", "run_after", "created_at"),
        Index("ix_jobs_memory", "memory_id", "created_at"),
        CheckConstraint("status IN ('queued','running','succeeded','failed')"),
    )

    id: Mapped[PrimaryKey]
    memory_id: Mapped[UUID] = mapped_column(ForeignKey("memory_items.id"))
    job_type: Mapped[str] = mapped_column(String(24), server_default="understand")
    status: Mapped[str] = mapped_column(String(24), server_default="queued")
    attempts: Mapped[int] = mapped_column(server_default="0")
    max_attempts: Mapped[int] = mapped_column(server_default="3")
    last_error: Mapped[str | None]
    run_after: Mapped[Created]
    created_at: Mapped[Created]
    updated_at: Mapped[Updated]
