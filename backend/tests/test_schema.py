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
