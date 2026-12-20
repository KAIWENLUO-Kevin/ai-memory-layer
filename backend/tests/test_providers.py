from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.services.llm import (
    EmbeddingResult,
    FakeEmbeddingProvider,
    FakeLLMProvider,
    OpenAICompatibleEmbeddingProvider,
    OpenAICompatibleLLMProvider,
    UnderstandingResult,
)


def test_deterministic_fakes():
    llm = FakeLLMProvider()
    args = ("Title", "text", "read")
    assert llm.understand_memory(*args) == llm.understand_memory(*args)
    embedder = FakeEmbeddingProvider(dim=7)
    result = embedder.embed_texts(["a", "b"])
    assert result == embedder.embed_texts(["a", "b"])
    assert result.dim == len(result.vectors[0]) == 7
    assert result.vectors[0] != result.vectors[1]


def test_invalid_results():
    with pytest.raises(ValidationError):
        UnderstandingResult(summary="s", key_points=[], inferred_use_case="u", tags=["tag"] * 6)
    with pytest.raises(ValidationError):
        EmbeddingResult(vectors=[[1.0]], dim=2, model_name="test")


def test_chat_json_validation():
    client = Mock()
    message = SimpleNamespace(content="not JSON")
    client.chat.completions.create.return_value.choices = [SimpleNamespace(message=message)]
    provider = OpenAICompatibleLLMProvider(client=client)
    with pytest.raises(ValueError):
        provider.understand_memory("a", "b", None)
    message.content = '{"summary":"ok","key_points":[],"tags":[],"inferred_use_case":"read"}'
    assert provider.understand_memory("a", "b", None).summary == "ok"


def test_embedding_order_and_missing_vector():
    client = Mock()
    response = client.embeddings.create.return_value
    response.data = [
        SimpleNamespace(index=1, embedding=[0, 1]),
        SimpleNamespace(index=0, embedding=[1, 0]),
    ]
    provider = OpenAICompatibleEmbeddingProvider(client=client, dim=2)
    assert provider.embed_texts(["a", "b"]).vectors == [[1, 0], [0, 1]]
    response.data.pop()
    with pytest.raises(ValueError):
        provider.embed_texts(["a", "b"])
