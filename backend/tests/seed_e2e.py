"""Spec 005 local-only fixture. Run with PYTHONPATH=. after migration, Worker stopped."""

import os
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text

from app.core.config import settings
from app.core.db import SessionLocal, engine, verify_embedding_dim
from app.models import Base, IngestionJob, MemoryItem
from app.schemas.capture import CaptureInput
from app.services.capture import capture, latest_job
from app.services.llm import FakeEmbeddingProvider, FakeLLMProvider
from app.workers.ingestion_worker import process_next_job


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def verify():
    url = engine.url
    require(
        os.environ.get("DATABASE_URL")
        and os.environ.get("USE_FAKE_PROVIDERS", "").lower() == "true"
        and settings.use_fake_providers
        and url.host == "127.0.0.1"
        and url.port == 55432
        and not url.query
        and url.database == "memory_e2e",
        "Requires explicit loopback memory_e2e and Fake providers",
    )
    with engine.connect() as conn:
        require(conn.scalar(text("select current_database()")) == "memory_e2e", "Wrong database")
        require(conn.scalar(text("select current_schema()")) == "public", "Wrong schema")
        for table in [*Base.metadata.tables, "alembic_version"]:
            namespace = conn.scalar(
                text("""
                SELECT relnamespace::regnamespace::text FROM pg_class
                WHERE oid=to_regclass(:name) AND relkind='r'
            """),
                {"name": table},
            )
            require(namespace == "public", f"Unexpected or missing table: {table}")
        require(
            conn.scalars(text("select version_num from public.alembic_version")).all() == ["003"],
            "Wrong revision",
        )
        verify_embedding_dim(conn)
    print(
        "Verified memory_e2e.public, revision 003, all business tables, Fake providers, dimension",
        settings.embedding_dim,
    )


# name, age in days, status, next review relative to now
CASES = [
    ("向量索引", 10, "inbox", None),
    ("语义搜索", 12, "inbox", None),
    ("检索评估", 14, "inbox", None),
    ("向量距离", 16, "inbox", None),
    ("候选召回", 18, "inbox", None),
    ("近期实验", 1, "inbox", None),
    ("近期笔记", 2, "inbox", None),
    ("到期复习", 15, "snoozed", -1),
    ("下周复习", 17, "snoozed", 7),
    ("归档", 20, "archived", None),
    ("冷却中", 20, "done", 19),
    ("冷却结束", 45, "done", -5),
    ("失败重试", 1, "inbox", None),
]


def seed():
    with SessionLocal.begin() as s:
        require(
            not s.scalar(
                select(IngestionJob.id)
                .where(IngestionJob.status.in_(["running", "queued"]))
                .limit(1)
            ),
            "Drain and stop the Worker first",
        )
        ids = []
        for name, *_ in CASES:
            result = capture(
                s,
                CaptureInput(
                    source_type="web_note",
                    raw_title=f"pgvector · {name}",
                    raw_content=f"pgvector HNSW 向量检索实验，比较索引速度与召回率。\n\n## {name}\n\n本节记录{name}的对照结果。",
                    user_intent=f"复盘{name}，用于检索方案评审。",
                ),
            )
            require(not result.deduplicated, "Use a fresh isolated database")
            ids.append(result.memory_id)
    llm, embedding = FakeLLMProvider(), FakeEmbeddingProvider()
    with SessionLocal() as s:
        for job in ("understand", "link"):
            for _ in ids:
                require(
                    process_next_job(s, llm, embedding, job_type=job), "Missing job; stop Worker"
                )
    now = datetime.now(UTC)
    with SessionLocal.begin() as s:
        for mid, (name, age, status, due) in zip(ids, CASES, strict=True):
            item = s.get_one(MemoryItem, mid)
            require(
                item.processing_status == "ready"
                and latest_job(s, mid, "link").status == "succeeded",
                "Pipeline did not complete",
            )
            item.created_at = now - timedelta(days=age)
            item.consumption_status = status
            if due is not None:
                item.next_review_at = now + timedelta(days=due)
                if status == "done":
                    item.last_interacted_at = item.next_review_at - timedelta(days=30)
            if name == "失败重试":
                job = latest_job(s, mid)
                job.status = "failed"
                job.last_error = "embedding: operation failed"
                job.attempts = job.max_attempts
                item.processing_status = "failed"
    print("Seeded", len(ids), "fixtures after understand, embed and link")


if __name__ == "__main__":
    verify()
    if sys.argv[1:] == ["seed"]:
        seed()
    elif sys.argv[1:] != ["check"]:
        raise SystemExit("Specify check or seed")
