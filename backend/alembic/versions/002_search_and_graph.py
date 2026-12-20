"""Hybrid search indexes and graph/queue invariants."""

import logging

import sqlalchemy as sa

from alembic import op
from app.core.config import settings

revision = "002"
down_revision = "001"

TRIGRAM = (
    ("memory_chunks", "chunk_text", "chunk_text"),
    ("memory_items", "title", "title"),
    ("memory_items", "user_intent", "intent"),
    ("memory_items", "ai_summary", "summary"),
)


def _edge_keys(ondelete):
    for column in ("source_memory_id", "target_memory_id"):
        name = f"memory_edges_{column}_fkey"
        op.drop_constraint(name, "memory_edges", type_="foreignkey")
        op.create_foreign_key(
            name, "memory_edges", "memory_items", [column], ["id"], ondelete=ondelete
        )


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm SCHEMA public")
    for table, column, suffix in TRIGRAM:
        op.create_index(
            f"ix_{table}_{suffix}_trgm",
            table,
            [column],
            postgresql_using="gin",
            postgresql_ops={column: "gin_trgm_ops"},
        )
    if settings.embedding_dim <= 2000:
        op.create_index(
            "ix_memory_chunks_embedding_hnsw",
            "memory_chunks",
            ["embedding"],
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        )
    else:
        logging.getLogger(__name__).warning(
            "Skipping HNSW: embedding dimension %d exceeds 2000", settings.embedding_dim
        )
    op.drop_index("ix_jobs_due")
    op.create_index(
        "ix_jobs_due", "ingestion_jobs", ["job_type", "status", "run_after", "created_at"]
    )
    op.create_check_constraint(
        "ck_job_type", "ingestion_jobs", "job_type IN ('understand','embed','link')"
    )
    op.create_index(
        "uq_jobs_active_per_memory_type",
        "ingestion_jobs",
        ["memory_id", "job_type"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued','running')"),
    )
    op.create_check_constraint(
        "ck_edge_distinct", "memory_edges", "source_memory_id <> target_memory_id"
    )
    op.create_check_constraint(
        "ck_edge_relation",
        "memory_edges",
        "relation_type IN ('related_topic','same_project','follow_up','contradicts')",
    )
    op.execute("""CREATE UNIQUE INDEX uq_memory_edges_pair ON memory_edges
      (LEAST(source_memory_id,target_memory_id), GREATEST(source_memory_id,target_memory_id))""")
    _edge_keys("CASCADE")


def downgrade():
    _edge_keys(None)
    op.drop_index("uq_memory_edges_pair")
    for name in ("ck_edge_distinct", "ck_edge_relation"):
        op.drop_constraint(name, "memory_edges", type_="check")
    op.drop_index("uq_jobs_active_per_memory_type")
    op.drop_constraint("ck_job_type", "ingestion_jobs", type_="check")
    op.drop_index("ix_jobs_due")
    op.create_index("ix_jobs_due", "ingestion_jobs", ["status", "run_after", "created_at"])
    # Never fall through search_path to a public index when HNSW was skipped.
    op.execute(
        """DO $$ BEGIN EXECUTE format('DROP INDEX IF EXISTS %I.ix_memory_chunks_embedding_hnsw', current_schema()); END $$"""
    )
    for table, _, suffix in TRIGRAM:
        op.drop_index(f"ix_{table}_{suffix}_trgm")
