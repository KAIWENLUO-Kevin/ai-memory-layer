from unittest.mock import Mock

import pytest
from sqlalchemy import func

from app.core.config import settings
from app.main import app
from app.models import MemoryChunk, MemoryEdge, MemoryItem
from app.schemas.capture import CaptureInput
from app.services.capture import capture
from app.services.llm import EmbeddingResult

URL = "/api/v1/search"


def vector(x, y):
    return [x, y] + [0] * (settings.embedding_dim - 2)


def add(session, body, xy=(0, 1), status="ready", **attrs):
    mid = capture(
        session, CaptureInput(source_type="web_note", raw_title="Title", raw_content=body)
    ).memory_id
    item = session.get_one(MemoryItem, mid)
    item.processing_status = status
    for k, v in attrs.items():
        setattr(item, k, v)
    for i, part in enumerate(body.split("\n")):
        session.add(
            MemoryChunk(
                memory_id=mid,
                chunk_index=i,
                chunk_text=part,
                embedding=vector(*xy),
                embedding_dim=settings.embedding_dim,
                embedding_model="test",
                tsv=func.to_tsvector("simple", part),
            )
        )
    session.commit()
    return mid


@pytest.fixture
def provider():
    from app.api.v1.routes import get_embedding_provider

    mock = Mock()
    mock.embed_texts.return_value = EmbeddingResult(
        vectors=[vector(1, 0)], dim=settings.embedding_dim, model_name="test"
    )
    app.dependency_overrides[get_embedding_provider] = lambda: mock
    yield mock
    app.dependency_overrides.pop(get_embedding_provider)


def test_sparse_filters(session, client, provider):
    text = "开头\n" + "文" * 420 + "这是混合检索的方案 next_review_at 987"
    mid = add(
        session,
        text,
        consumption_status="archived",
        title="远山",
        user_intent="安排东京行程",
        tags=["日历"],
        ai_summary="旅行攻略",
    )
    for state in ("pending", "failed", "processing"):
        add(session, text + state, (1, 0), state)
    for query in ["混合检索", "next_review_at", "987", "东京行程", "远山", "日历", "旅行攻略"]:
        response = client.post(URL, json={"query": " " + query + " "})
        assert response.status_code == 200
        data = response.json()
        assert data["query"] == query and data["total"] == 1
        (hit,) = data["items"]
        assert hit["memory_id"] == str(mid) and hit["user_intent"] == "安排东京行程"
        assert hit["match_sources"] == ["sparse"] and hit["dense_score"] is None
        assert query in hit["matched_snippet"] and len(hit["matched_snippet"]) <= 300
        assert hit["matched_chunk_index"] == (1 if query in text else None)
    for filters in [{"tags": ["其它"]}, {"consumption_status": ["done"]}]:
        assert not client.post(URL, json={"query": "混合检索", **filters}).json()["items"]
    assert (
        client.post(
            URL, json={"query": "混合检索", "tags": ["日历"], "consumption_status": ["archived"]}
        ).json()["total"]
        == 1
    )
    assert client.post(URL, json={"query": "unicorn"}).json()["items"] == []


def test_rrf(session, client, provider):
    dense = add(session, "other", (1, 0))
    both = add(session, "needle\nneedle twice", (0.8, 0.6))
    sparse = add(session, "needle")
    for i in range(4):
        other = add(session, f"extra{i}")
        session.add(
            MemoryEdge(
                source_memory_id=other,
                target_memory_id=both,
                strength=0.6 + i / 10,
                reason="ok",
                relation_type="same_project",
            )
        )
    session.commit()
    hits = client.post(URL, json={"query": "needle"}).json()["items"]
    assert hits[0]["memory_id"] == str(both)
    assert hits[0]["score"] == pytest.approx(2 / 62)
    assert hits[0]["match_sources"] == ["dense", "sparse"]
    assert [r["strength"] for r in hits[0]["related_memories"]] == pytest.approx([0.9, 0.8, 0.7])
    assert [h["memory_id"] for h in hits[1:]] == [str(sparse), str(dense)]
    assert len(client.post(URL, json={"query": "needle", "limit": 1}).json()["items"]) == 1
    provider.embed_texts.side_effect = ValueError("secret-note")
    response = client.post(URL, json={"query": "needle"})
    assert response.status_code == 503 and "secret-note" not in response.text


def test_validation(client):
    for body in [
        {"query": "  "},
        {"query": "q\0"},
        {"query": "x" * 501},
        {"tags": ["\0"]},
        {"limit": 0},
        {"limit": 51},
        {"consumption_status": ["bad"]},
    ]:
        assert client.post(URL, json={"query": "ok", **body}).status_code == 422


def test_partial_phrase_and_isolated_token(session, client, provider):
    mid = add(session, "河边的码头正准备举办烟花表演")
    add(session, "2025 城市地铁建设报告")
    assert not client.post(URL, json={"query": "2025 世界游泳锦标赛冠军名单"}).json()["items"]
    hits = client.post(URL, json={"query": "河边码头的烟花表演何时开始"}).json()["items"]
    assert hits[0]["memory_id"] == str(mid) and 0 < hits[0]["sparse_score"] < 1


def test_term_coverage_does_not_override_phrase(session, client, provider):
    phrase = add(session, "raincoat checklist")
    add(session, "forecast cart how to")
    hits = client.post(URL, json={"query": "raincoat checklist how to a"}).json()["items"]
    assert hits[0]["memory_id"] == str(phrase)


def test_best_dense_chunk(session, client, provider, monkeypatch):
    mid = add(session, "first\nsecond")
    from sqlalchemy import update

    session.execute(
        update(MemoryChunk).where(MemoryChunk.chunk_index == 1).values(embedding=vector(1, 0))
    )
    session.commit()
    monkeypatch.setattr(settings, "search_rrf_k", 10)
    hits = client.post(URL, json={"query": "unrelated"}).json()["items"]
    assert len(hits) == 1 and hits[0]["memory_id"] == str(mid)
    assert hits[0]["matched_chunk_index"] == 1 and hits[0]["matched_snippet"] == "second"
    assert hits[0]["score"] == pytest.approx(1 / 11)


def test_tsvector_exact_terms(session, client, provider, monkeypatch):
    add(session, "save_snapshot after cache refresh version 123")
    monkeypatch.setattr(settings, "search_min_sparse_score", 1)
    (hit,) = client.post(URL, json={"query": "123 save_snapshot"}).json()["items"]
    assert hit["sparse_score"] == 1 and hit["matched_chunk_index"] == 0


@pytest.mark.parametrize("query", ["C++", "A/B 测试", "AI 绘画", "os", "io"])
def test_ascii_substrings_are_not_hits(session, client, provider, query):
    add(
        session,
        "cache android binary email iostream ostree PostgreSQL location os_name disk_io c_driver",
    )
    assert client.post(URL, json={"query": query}).json()["items"] == []
    mid = add(session, "资料：" + query + " 说明")
    hits = client.post(URL, json={"query": query}).json()["items"]
    assert [hit["memory_id"] for hit in hits] == [str(mid)]


@pytest.mark.parametrize(
    "filters",
    [
        {"tags": ["  "]},
        {"tags": ["x" * 101]},
        {"tags": ["x"] * 21},
        {"consumption_status": ["inbox"] * 5},
    ],
)
def test_filter_limits(client, provider, filters):
    assert client.post(URL, json={"query": "ok", **filters}).status_code == 422
    provider.embed_texts.assert_not_called()


def test_dense_filter_before_scan_and_zero_chunks(session, client, provider):
    # A single ineligible item can occupy even an oversampled global KNN window.
    add(session, "\n".join(["distractor"] * 205), (1, 0))
    mid = add(session, "zero\nvalid", (0, 0), tags=["focus"], consumption_status="done")
    from sqlalchemy import update

    session.execute(
        update(MemoryChunk)
        .where(MemoryChunk.memory_id == mid, MemoryChunk.chunk_index == 1)
        .values(embedding=vector(0.8, 0.6))
    )
    session.commit()
    for filters in [{"tags": ["focus"]}, {"consumption_status": ["done"]}]:
        (hit,) = client.post(URL, json={"query": "unrelated", **filters}).json()["items"]
        assert hit["memory_id"] == str(mid) and hit["matched_chunk_index"] == 1
        assert hit["dense_score"] == pytest.approx(0.8)


def test_provider_reuse_and_redaction(client, monkeypatch, request):
    from pydantic import SecretStr

    from app.api.v1 import routes

    request.addfinalizer(routes._real_embedder.cache_clear)
    monkeypatch.setattr(settings, "use_fake_providers", False)
    monkeypatch.setattr(settings, "embedding_api_key", SecretStr(""))
    response = client.post(URL, json={"query": "private-search"})
    assert response.status_code == 503 and "private-search" not in response.text
    factory = Mock(side_effect=lambda **kwargs: object())
    monkeypatch.setattr(routes, "OpenAICompatibleEmbeddingProvider", factory)
    monkeypatch.setattr(settings, "embedding_api_key", SecretStr("offline-test"))
    one = routes.get_embedding_provider()
    assert routes.get_embedding_provider() is one
    monkeypatch.setattr(settings, "embedding_model", "other")
    assert routes.get_embedding_provider() is not one
    monkeypatch.setattr(settings, "embedding_api_key", SecretStr("rotated-test"))
    rotated = routes.get_embedding_provider()
    assert factory.call_count == 3
    monkeypatch.setattr(settings, "llm_timeout_seconds", settings.llm_timeout_seconds / 2)
    updated = routes.get_embedding_provider()
    assert updated is not rotated and routes.get_embedding_provider() is updated
    assert factory.call_count == 4


def test_unfiltered_dense_excludes_nan_distance(session, client, provider):
    add(session, "zero", (0, 0))
    mid = add(session, "valid", (1, 0))
    (hit,) = client.post(URL, json={"query": "unrelated"}).json()["items"]
    assert hit["memory_id"] == str(mid) and hit["match_sources"] == ["dense"]
