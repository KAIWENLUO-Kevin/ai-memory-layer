from datetime import timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import IngestionJob, MemoryChunk, MemoryEdge, MemoryItem
from app.schemas.capture import CaptureInput
from app.services.capture import capture, enqueue, latest_job
from app.services.llm import FakeEmbeddingProvider, FakeLLMProvider
from app.workers.ingestion_worker import process_next_job

LLM = FakeLLMProvider()


class Identical(FakeEmbeddingProvider):
    def embed_texts(self, texts):
        return super().embed_texts(["same"] * len(texts))


def seed(session, n):
    ids = []
    for i in range(n):
        result = capture(
            session,
            CaptureInput(
                source_type="web_note",
                raw_content=f"body{i}",
                raw_title="Title",
                user_intent="Plan",
            ),
        )
        ids.append(result.memory_id)
        session.commit()
        assert process_next_job(session, LLM, Identical())
        assert session.get_one(MemoryItem, result.memory_id).processing_status == "ready"
    return ids


def test_context_and_dedupe(session, client):
    (mid,) = seed(session, 1)
    enqueue(session, session.get_one(MemoryItem, mid))
    session.commit()
    embed = Mock(wraps=Identical())
    assert process_next_job(session, LLM, embed, job_type="understand")
    value = embed.embed_texts.call_args.args[0][0]
    assert all(word in value for word in ["Title", "Plan", "offline", "body0"])
    assert session.scalar(select(MemoryChunk.chunk_text)) == "body0"
    assert (
        len(session.scalars(select(IngestionJob).where(IngestionJob.job_type == "link")).all()) == 1
    )
    expected = str(latest_job(session, mid).id)
    repeat = client.post(
        "/api/v1/captures", json={"source_type": "web_note", "raw_content": "body0"}
    )
    assert repeat.json()["job_id"] == expected
    llm = Mock()
    assert process_next_job(session, llm, embed)
    assert latest_job(session, mid, "link").status == "succeeded"
    llm.link_memories.assert_not_called()


def test_filtered_edges(session, client):
    a, b, c = seed(session, 3)
    from app.services.llm import LinkResult, ProposedEdge

    observations = []

    def propose(source, candidates):
        observations.append(
            (session.in_transaction(), source.memory_id, {c.memory_id for c in candidates})
        )
        return LinkResult(
            edges=[
                ProposedEdge(target_memory_id=t, strength=s, reason="ok", relation_type="follow_up")
                for t, s in [(a, 1), (uuid4(), 1), (c, 0.49), (b, 0.5), (b, 0.9)]
            ]
        )

    llm = Mock()
    llm.link_memories.side_effect = propose
    assert process_next_job(session, llm, Identical(), job_type="link")
    assert observations == [(False, a, {b, c})]
    edge = session.scalars(select(MemoryEdge)).one()
    assert edge.strength == 0.9 and edge.target_memory_id == b
    for mid, other, direction in [(a, b, "outgoing"), (b, a, "incoming")]:
        path = f"/api/v1/memories/{mid}"
        related = client.get(path + "/edges").json()
        assert related == client.get(path).json()["related_memories"]
        assert related[0]["memory_id"] == str(other) and related[0]["direction"] == direction
    assert client.get(f"/api/v1/memories/{uuid4()}/edges").status_code == 404
    assert process_next_job(session, LLM, Identical())
    edges = session.scalars(select(MemoryEdge)).all()
    assert len(edges) == 2 and all(e.source_memory_id == b for e in edges)


def test_link_failure(session, caplog):
    a, _ = seed(session, 2)
    llm = Mock()
    llm.link_memories.side_effect = RuntimeError("secret-note")
    job = latest_job(session, a, "link")
    for attempt in range(1, 4):
        job.run_after = job.created_at - timedelta(minutes=1)
        session.commit()
        assert process_next_job(session, llm, Identical())
        assert job.status == ("queued" if attempt < 3 else "failed") and job.attempts == attempt
        assert session.get_one(MemoryItem, a).processing_status == "ready"
        assert "secret-note" not in job.last_error + caplog.text


@pytest.mark.parametrize("fail", [False, True])
def test_link_fencing(session, test_engine, fail):
    a, _ = seed(session, 2)

    def delayed(source, candidates):
        with Session(test_engine) as other:
            job = latest_job(other, a, "link")
            job.updated_at = func.clock_timestamp() - timedelta(minutes=6)
            other.commit()
            process_next_job(other, LLM, Identical())
        if fail:
            raise RuntimeError()
        result = LLM.link_memories(source, candidates)
        result.edges[0].reason = "stale"
        return result

    llm = Mock()
    llm.link_memories.side_effect = delayed
    assert process_next_job(session, llm, Identical())
    assert latest_job(session, a, "link").status == "succeeded"
    assert session.scalars(select(MemoryEdge)).one().reason != "stale"


def test_candidate_and_edge_limits(session, monkeypatch):
    from app.core.config import settings

    a, *others = seed(session, 6)
    session.get_one(MemoryItem, others[-1]).processing_status = "failed"
    session.commit()
    monkeypatch.setattr(settings, "link_candidate_k", 3)
    monkeypatch.setattr(settings, "link_max_edges", 2)
    llm = Mock(wraps=LLM)
    assert process_next_job(session, llm, Identical())
    candidates = llm.link_memories.call_args.args[1]
    assert len(candidates) == 3
    assert not {a, others[-1]}.intersection(c.memory_id for c in candidates)
    assert len(session.scalars(select(MemoryEdge)).all()) == 2


def test_db_guards(session):
    from sqlalchemy.exc import IntegrityError

    a, b = seed(session, 2)
    assert process_next_job(session, LLM, Identical())
    for job_type in ["link", "unknown"]:
        with pytest.raises(IntegrityError), session.begin_nested():
            session.add(IngestionJob(memory_id=b, job_type=job_type))
    for target, relation in [(a, "related_topic"), (b, "related_topic")]:
        with pytest.raises(IntegrityError), session.begin_nested():
            session.add(
                MemoryEdge(
                    source_memory_id=b,
                    target_memory_id=target,
                    relation_type=relation,
                    strength=1,
                    reason="ok",
                )
            )
    session.delete(session.scalars(select(MemoryEdge)).one())
    session.flush()
    with pytest.raises(IntegrityError), session.begin_nested():
        session.add(
            MemoryEdge(
                source_memory_id=b,
                target_memory_id=a,
                relation_type="unknown",
                strength=1,
                reason="ok",
            )
        )


def test_link_ignores_nan_chunk(session):
    from app.core.config import settings
    from app.services.graph import link_inputs

    a, b = seed(session, 2)
    session.add(
        MemoryChunk(
            memory_id=b,
            chunk_index=1,
            chunk_text="zero",
            embedding=[0] * settings.embedding_dim,
            embedding_model="fake-v1",
            embedding_dim=settings.embedding_dim,
            tsv=func.to_tsvector("simple", "zero"),
        )
    )
    session.commit()
    _, candidates = link_inputs(session, a)
    assert [c.memory_id for c in candidates] == [b]
    assert candidates[0].similarity == pytest.approx(1)
    session.execute(MemoryChunk.__table__.delete().where(MemoryChunk.memory_id == a))
    assert link_inputs(session, a)[1] == []


def test_edge_write_order():
    from sqlalchemy.dialects import postgresql

    from app.services.graph import write_edges
    from app.services.llm import ProposedEdge

    a, b, c, d = sorted(uuid4() for _ in range(4))
    session = Mock()
    edges = [
        ProposedEdge(target_memory_id=mid, strength=0.8, relation_type="follow_up", reason="ok")
        for mid in (d, a, c)
    ]
    write_edges(session, b, edges)
    params = session.execute.call_args.args[0].compile(dialect=postgresql.dialect()).params
    assert [params[f"target_memory_id_m{i}"] for i in range(3)] == [a, c, d]
