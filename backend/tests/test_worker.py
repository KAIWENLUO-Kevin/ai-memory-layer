from hashlib import sha256
from uuid import UUID

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import IngestionJob, MemoryChunk, MemoryItem, RawCapture
from app.services.llm import FakeEmbeddingProvider, FakeLLMProvider
from app.workers.ingestion_worker import process_next_job

INTENT = "  用作参考 🧭\r\nKeep  THIS!\t "
BODY = "  alpha beta  \r\n\r\n" + "xyz " * 620
LLM = FakeLLMProvider()
EMBED = FakeEmbeddingProvider()


@pytest.fixture
def captured(client):
    response = client.post(
        "/api/v1/captures",
        json={
            "source_type": "chrome_ext",
            "source_url": "https://example.org/",
            "raw_title": " Title ",
            "raw_content": BODY,
            "user_intent": INTENT,
            "metadata": {"selection": "example"},
        },
    )
    assert response.status_code == 202
    return UUID(response.json()["memory_id"])


def test_preservation_and_idempotence(captured, session, client):
    before = session.execute(select(RawCapture.__table__)).one()
    assert before.raw_content == BODY and before.raw_title == " Title "
    assert before.content_hash == sha256(BODY.encode()).hexdigest()
    assert before.metadata == {"selection": "example"}
    assert process_next_job(session, LLM, EMBED)
    assert not process_next_job(session, LLM, EMBED)
    detail = client.get(f"/api/v1/memories/{captured}").json()
    assert detail["processing_status"] == "ready"
    assert detail["ingestion_job"]["status"] == "succeeded"
    assert detail["user_intent"] == INTENT
    assert detail["ai_summary"] and detail["ai_key_points"] and detail["ai_inferred_use_case"]
    assert 0 < len(detail["tags"]) <= 5
    assert detail["cleaned_markdown"].startswith("alpha beta\n\n")
    query = select(MemoryChunk).order_by(MemoryChunk.chunk_index)
    chunks = session.scalars(query).all()
    texts = [c.chunk_text for c in chunks]
    assert texts[0] == "alpha beta" and len(texts) >= 4
    assert "".join(texts[1:]) == ("xyz " * 620).strip()
    for i, chunk in enumerate(chunks):
        assert chunk.chunk_index == i and len(chunk.chunk_text) <= 1000
        assert chunk.embedding_dim == len(chunk.embedding) == settings.embedding_dim
        assert chunk.embedding_model == EMBED.embed_texts([chunk.chunk_text]).model_name
        assert chunk.tsv
    session.scalar(select(IngestionJob)).status = "queued"
    session.commit()
    assert process_next_job(session, LLM, EMBED)
    assert [c.chunk_text for c in session.scalars(query)] == texts
    assert session.get(MemoryItem, captured).user_intent == INTENT
    assert session.execute(select(RawCapture.__table__)).one() == before


class BrokenEmbedder:
    def embed_texts(self, texts):
        raise RuntimeError("sk-test-secret private note")


def test_backoff_and_manual_retry(captured, session, client, caplog):
    url = f"/api/v1/memories/{captured}"
    original_id = session.scalar(select(IngestionJob.id))
    for attempt in range(1, 4):
        start = session.scalar(select(func.clock_timestamp()))
        assert process_next_job(session, LLM, BrokenEmbedder())
        job = session.get(IngestionJob, original_id)
        assert job.attempts == attempt
        assert job.last_error and "sk-test-secret" not in job.last_error + caplog.text
        assert "private note" not in job.last_error + caplog.text
        assert not process_next_job(session, LLM, EMBED)
        memory = session.get(MemoryItem, captured)
        assert memory.ai_summary is None and memory.user_intent == INTENT
        assert session.scalar(select(MemoryChunk)) is None
        if attempt < 3:
            assert job.status == "queued" and memory.processing_status == "pending"
            assert (job.run_after - start).total_seconds() >= 2 ** (attempt - 1)
            job.run_after = start
            session.commit()
        else:
            assert job.status == memory.processing_status == "failed"
    result = client.post(url + "/retry")
    assert result.status_code == 202
    new_id = result.json()["job_id"]
    assert new_id != str(original_id)
    assert client.post(url + "/retry").status_code == 409
    assert process_next_job(session, LLM, EMBED)
    detail = client.get(url).json()
    assert detail["processing_status"] == "ready" and detail["user_intent"] == INTENT
    assert detail["ingestion_job"]["id"] == new_id
    assert session.get(IngestionJob, original_id).status == "failed"


def test_skip_locked(captured, session, test_engine):
    with Session(test_engine) as other:
        other.scalar(select(IngestionJob).with_for_update())
        assert not process_next_job(session, LLM, EMBED)
    assert process_next_job(session, LLM, EMBED)


def test_failed_chunk_insert_restores_old_chunks(captured, session):
    from sqlalchemy import text

    assert process_next_job(session, LLM, EMBED)
    old_ids = set(session.scalars(select(MemoryChunk.id)))
    assert old_ids
    # This constraint is local to the disposable test schema. Only new writes fail.
    session.execute(text("ALTER TABLE memory_chunks ADD CHECK (chunk_index < 0) NOT VALID"))
    job = session.scalar(select(IngestionJob))
    job.status = "queued"
    session.commit()
    assert process_next_job(session, LLM, EMBED)
    assert job.status == "queued" and job.attempts == 1
    assert job.last_error == "storage: database failed"
    assert set(session.scalars(select(MemoryChunk.id))) == old_ids
