from sqlalchemy import inspect, text

from app.core.config import settings


def test_migration(db):
    assert set(inspect(db).get_table_names()) == {
        "alembic_version",
        "raw_captures",
        "memory_items",
        "memory_chunks",
        "memory_edges",
        "recall_events",
        "feedback_actions",
        "ingestion_jobs",
    }
    assert db.scalar(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'"))
    assert (
        db.scalar(
            text(
                "SELECT extnamespace::regnamespace::text FROM pg_extension WHERE extname = 'vector'"
            )
        )
        == "public"
    )
    columns = dict(
        db.execute(
            text("""
        SELECT attname, format_type(atttypid, atttypmod) FROM pg_attribute
        WHERE attrelid = 'memory_chunks'::regclass
    """)
        ).all()
    )
    assert columns["embedding"] == f"vector({settings.embedding_dim})"
    assert columns["tsv"] == "tsvector"


def test_round_trip(db, monkeypatch):
    from pathlib import Path

    import pytest
    from alembic.config import Config

    from alembic import command

    config = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
    config.attributes.update(connection=db, schema=db.scalar(text("select current_schema()")))

    def indexes():
        return dict(
            db.execute(
                text("SELECT indexname,indexdef FROM pg_indexes WHERE schemaname=current_schema()")
            ).all()
        )

    assert "uq_memory_edges_pair" in indexes()
    command.downgrade(config, "001")
    assert "uq_memory_edges_pair" not in indexes()
    assert "job_type" not in indexes()["ix_jobs_due"]
    command.upgrade(config, "head")
    idx = indexes()
    assert "job_type, status, run_after, created_at" in idx["ix_jobs_due"]
    assert "WHERE" in idx["uq_jobs_active_per_memory_type"]
    assert sum("gin_trgm_ops" in v for v in idx.values()) == 4
    assert "vector_cosine_ops" in idx["ix_memory_chunks_embedding_hnsw"]
    assert all(
        fk["options"]["ondelete"] == "CASCADE"
        for fk in inspect(db).get_foreign_keys("memory_edges")
    )
    from app.core.db import verify_embedding_dim

    verify_embedding_dim(db)
    monkeypatch.setattr(settings, "embedding_dim", 2001)
    with pytest.raises(RuntimeError, match="2001"):
        verify_embedding_dim(db)
    command.downgrade(config, "001")
    db.execute(text("ALTER TABLE memory_chunks ALTER COLUMN embedding TYPE vector(2001)"))
    command.upgrade(config, "head")
    verify_embedding_dim(db)
    assert "ix_memory_chunks_embedding_hnsw" not in indexes()
    command.downgrade(config, "001")
