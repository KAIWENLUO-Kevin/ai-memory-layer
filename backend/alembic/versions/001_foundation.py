"""Create the seven memory pipeline tables."""

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from alembic import op
from app.core.config import settings

revision = "001"
down_revision = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public;")
    op.create_table(
        "raw_captures",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("raw_title", sa.Text(), nullable=True),
        sa.Column("raw_content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "captured_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_raw_captures_content_hash"), "raw_captures", ["content_hash"], unique=False
    )
    op.create_table(
        "memory_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("raw_capture_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("canonical_url", sa.Text(), nullable=True),
        sa.Column("cleaned_markdown", sa.Text(), server_default="", nullable=False),
        sa.Column("user_intent", sa.Text(), nullable=True),
        sa.Column("ai_summary", sa.Text(), nullable=True),
        sa.Column("ai_key_points", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ai_inferred_use_case", sa.Text(), nullable=True),
        sa.Column("tags", sa.ARRAY(sa.Text()), server_default="{}", nullable=False),
        sa.Column(
            "processing_status", sa.String(length=24), server_default="pending", nullable=False
        ),
        sa.Column(
            "consumption_status", sa.String(length=24), server_default="inbox", nullable=False
        ),
        sa.Column("resurface_score", sa.Double(), server_default="0", nullable=False),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_interacted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("consumption_status IN ('inbox','snoozed','done','archived')"),
        sa.CheckConstraint("processing_status IN ('pending','processing','ready','failed')"),
        sa.ForeignKeyConstraint(
            ["raw_capture_id"],
            ["raw_captures.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_memory_items_created_at"), "memory_items", ["created_at"], unique=False
    )
    op.create_index(
        op.f("ix_memory_items_raw_capture_id"), "memory_items", ["raw_capture_id"], unique=False
    )
    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("memory_id", sa.Uuid(), nullable=False),
        sa.Column("job_type", sa.String(length=24), server_default="understand", nullable=False),
        sa.Column("status", sa.String(length=24), server_default="queued", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="3", nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "run_after", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("status IN ('queued','running','succeeded','failed')"),
        sa.ForeignKeyConstraint(
            ["memory_id"],
            ["memory_items.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_jobs_due", "ingestion_jobs", ["status", "run_after", "created_at"], unique=False
    )
    op.create_index("ix_jobs_memory", "ingestion_jobs", ["memory_id", "created_at"], unique=False)
    op.create_table(
        "memory_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("memory_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(settings.embedding_dim), nullable=False),
        sa.Column("embedding_model", sa.String(length=128), nullable=False),
        sa.Column("embedding_dim", sa.Integer(), nullable=False),
        sa.Column("tsv", postgresql.TSVECTOR(), nullable=False),
        sa.CheckConstraint("embedding_dim = vector_dims(embedding)"),
        sa.ForeignKeyConstraint(["memory_id"], ["memory_items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("memory_id", "chunk_index"),
    )
    op.create_index(
        "ix_memory_chunks_tsv", "memory_chunks", ["tsv"], unique=False, postgresql_using="gin"
    )
    op.create_table(
        "memory_edges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_memory_id", sa.Uuid(), nullable=False),
        sa.Column("target_memory_id", sa.Uuid(), nullable=False),
        sa.Column("relation_type", sa.String(length=32), nullable=False),
        sa.Column("strength", sa.Double(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("strength BETWEEN 0 AND 1"),
        sa.ForeignKeyConstraint(
            ["source_memory_id"],
            ["memory_items.id"],
        ),
        sa.ForeignKeyConstraint(
            ["target_memory_id"],
            ["memory_items.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_memory_edges_source_memory_id"), "memory_edges", ["source_memory_id"], unique=False
    )
    op.create_index(
        op.f("ix_memory_edges_target_memory_id"), "memory_edges", ["target_memory_id"], unique=False
    )
    op.create_table(
        "recall_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("memory_id", sa.Uuid(), nullable=False),
        sa.Column("surface", sa.String(length=32), nullable=False),
        sa.Column("reason_text", sa.Text(), nullable=False),
        sa.Column("evidence_memory_ids", sa.ARRAY(sa.Uuid()), nullable=False),
        sa.Column("rank_position", sa.Integer(), nullable=False),
        sa.Column(
            "shown_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["memory_id"],
            ["memory_items.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_recall_events_memory_id"), "recall_events", ["memory_id"], unique=False
    )
    op.create_table(
        "feedback_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("memory_id", sa.Uuid(), nullable=False),
        sa.Column("recall_event_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("snooze_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["memory_id"],
            ["memory_items.id"],
        ),
        sa.ForeignKeyConstraint(
            ["recall_event_id"],
            ["recall_events.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_feedback_actions_memory_id"), "feedback_actions", ["memory_id"], unique=False
    )
    op.create_index(
        op.f("ix_feedback_actions_recall_event_id"),
        "feedback_actions",
        ["recall_event_id"],
        unique=False,
    )


def downgrade() -> None:
    # The extension is database-wide and may already have other consumers.
    op.drop_table("feedback_actions")
    op.drop_table("recall_events")
    op.drop_table("memory_edges")
    op.drop_table("memory_chunks")
    op.drop_table("ingestion_jobs")
    op.drop_table("memory_items")
    op.drop_table("raw_captures")
