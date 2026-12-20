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
    assert not process_next_job(session, LLM, EMBED, job_type="understand")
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
    session.scalar(
        select(IngestionJob).where(IngestionJob.job_type == "understand")
    ).status = "queued"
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
    job = session.scalar(select(IngestionJob).where(IngestionJob.job_type == "understand"))
    job.status = "queued"
    session.commit()
    assert process_next_job(session, LLM, EMBED)
    assert job.status == "queued" and job.attempts == 1
    assert job.last_error == "storage: database failed"
    assert set(session.scalars(select(MemoryChunk.id))) == old_ids


def test_context_limit_and_short_paragraphs(captured, session, monkeypatch):
    from unittest.mock import Mock

    from app.workers.ingestion_worker import split_chunks

    monkeypatch.setattr(settings, "llm_max_content_chars", 7)
    llm = Mock(wraps=LLM)
    assert process_next_job(session, llm, EMBED)
    llm.understand_memory.assert_called_once_with("Title", "alpha b", INTENT)
    assert session.scalar(select(RawCapture.raw_content)) == BODY
    assert (
        session.get(MemoryItem, captured).cleaned_markdown
        == "alpha beta\n\n" + ("xyz " * 620).strip()
    )
    short = "a\n\nb\n\n" + "c" * 994
    assert split_chunks(short + "\n\nd") == [short, "d"]


@pytest.mark.parametrize("stage", ["llm", "embedding"])
def test_model_calls_leave_rows_unlocked(captured, session, client, test_engine, stage):
    from unittest.mock import Mock

    # Reprocess with existing chunks so both tables have rows to lock.
    assert process_next_job(session, LLM, EMBED)
    session.scalar(
        select(IngestionJob).where(IngestionJob.job_type == "understand")
    ).status = "queued"
    session.commit()
    observations = []

    def probe(*args):
        observations.append(session.in_transaction())
        with Session(test_engine) as other:
            for model in (MemoryItem, MemoryChunk):
                assert other.scalar(select(model).with_for_update(nowait=True))
        url = f"/api/v1/memories/{captured}"
        detail = client.get(url).json()
        observations.extend([detail["processing_status"], detail["ingestion_job"]["status"]])
        repeat = client.post(
            "/api/v1/captures", json={"source_type": "web_note", "raw_content": BODY}
        )
        observations.extend([repeat.status_code, client.post(url + "/retry").status_code])
        return LLM.understand_memory(*args) if stage == "llm" else EMBED.embed_texts(*args)

    llm, embedder = Mock(wraps=LLM), Mock(wraps=EMBED)
    method = llm.understand_memory if stage == "llm" else embedder.embed_texts
    method.side_effect = probe
    assert process_next_job(session, llm, embedder)
    assert observations == [False, "processing", "running", 200, 409]
    assert session.get(MemoryItem, captured).processing_status == "ready"


@pytest.mark.parametrize("old_fails", [False, True])
def test_stale_lease_cannot_overwrite_new_claim(captured, session, test_engine, old_fails):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import timedelta
    from threading import Event
    from unittest.mock import Mock

    started, finish = Event(), Event()

    def delayed(title, content, intent):
        started.set()
        assert finish.wait(10)
        if old_fails:
            raise RuntimeError("late failure")
        return LLM.understand_memory(title, content, intent)

    def old_worker():
        with Session(test_engine) as old:
            llm = Mock()
            llm.understand_memory.side_effect = delayed
            return process_next_job(old, llm, EMBED)

    with ThreadPoolExecutor(max_workers=1) as pool:
        old_job = pool.submit(old_worker)
        try:
            assert started.wait(5)
            assert not process_next_job(session, LLM, EMBED)
            job = session.scalar(select(IngestionJob).with_for_update(nowait=True))
            job.updated_at = func.clock_timestamp() - timedelta(minutes=6)
            session.commit()
            observed = []

            def replacement(title, content, intent):
                finish.set()
                assert old_job.result(timeout=5)
                with Session(test_engine) as observer:
                    observed.append(observer.scalar(select(IngestionJob.status)))
                    observed.append(observer.scalar(select(MemoryChunk.id)))
                return LLM.understand_memory(title, "replacement", intent)

            llm = Mock()
            llm.understand_memory.side_effect = replacement
            assert process_next_job(session, llm, EMBED)
            assert observed == ["running", None]
            assert job.attempts == 1
            assert session.get(MemoryItem, captured).ai_summary == "replacement"
        finally:
            finish.set()


def test_expired_lease_at_limit_skips_models_and_allows_retry(captured, session, client):
    from datetime import timedelta
    from unittest.mock import Mock

    job = session.scalar(select(IngestionJob).where(IngestionJob.job_type == "understand"))
    job.status = "running"
    job.attempts, job.max_attempts = 1, 2
    job.updated_at = func.clock_timestamp() - timedelta(minutes=6)
    session.get(MemoryItem, captured).processing_status = "processing"
    session.commit()

    llm, embedder = Mock(wraps=LLM), Mock(wraps=EMBED)
    assert process_next_job(session, llm, embedder)
    assert job.attempts == job.max_attempts
    assert job.last_error == "worker: lease expired"
    assert job.status == session.get(MemoryItem, captured).processing_status == "failed"
    assert not process_next_job(session, llm, embedder)
    llm.understand_memory.assert_not_called()
    embedder.embed_texts.assert_not_called()

    url = f"/api/v1/memories/{captured}"
    retry = client.post(url + "/retry")
    assert retry.status_code == 202
    assert retry.json()["job_id"] != str(job.id)
    assert process_next_job(session, LLM, EMBED)
    detail = client.get(url).json()
    assert detail["processing_status"] == "ready"
    assert detail["ingestion_job"]["status"] == "succeeded"
    assert job.status == "failed"
