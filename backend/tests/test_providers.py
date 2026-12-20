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


def test_fenced_json_normalization_keeps_schema_strict():
    client = Mock()
    message = SimpleNamespace(
        content="""  ```json
    {"summary":"ok","key_points":["a","","  ","b"],"inferred_use_case":"read",
     "tags":["","a","b","  ","c","d","e","f"],"user_intent":"ignore"}
    ```  """
    )
    client.chat.completions.create.return_value.choices = [SimpleNamespace(message=message)]
    provider = OpenAICompatibleLLMProvider(client=client)
    result = provider.understand_memory("title", "body", None)
    assert result.key_points == ["a", "b"]
    assert result.tags == ["a", "b", "c", "d", "e"]
    message.content = '{"summary":"ok","key_points":[1],"inferred_use_case":"read","tags":[]}'
    with pytest.raises(ValidationError):
        provider.understand_memory("title", "body", None)


def test_embedding_batches_preserve_global_order():
    def respond(*, input, **kwargs):
        return SimpleNamespace(
            data=[
                SimpleNamespace(index=i, embedding=[int(input[i])])
                for i in reversed(range(len(input)))
            ]
        )

    client = Mock()
    client.embeddings.create.side_effect = respond
    provider = OpenAICompatibleEmbeddingProvider(client=client, dim=1)
    result = provider.embed_texts([str(i) for i in range(130)])
    assert [len(call.kwargs["input"]) for call in client.embeddings.create.call_args_list] == [
        64,
        64,
        2,
    ]
    assert result.vectors == [[i] for i in range(130)]


def test_link_json():
    from uuid import uuid4

    from app.services.llm import LinkMemoryContext

    client = Mock()
    message = SimpleNamespace(content='{"edges":[]}')
    client.chat.completions.create.return_value.choices = [SimpleNamespace(message=message)]
    provider = OpenAICompatibleLLMProvider(client)
    source = LinkMemoryContext(
        memory_id=uuid4(), title="untrusted-note", user_intent=None, tags=[], ai_summary=None
    )
    assert not provider.link_memories(source, []).edges
    request = client.chat.completions.create.call_args.kwargs
    assert request["response_format"] == {"type": "json_object"}
    assert "untrusted-note" not in request["messages"][0]["content"]
    import json

    edge = {
        "target_memory_id": str(uuid4()),
        "relation_type": "related_topic",
        "strength": 1,
        "reason": "ok",
    }
    for change in [
        {"strength": float("nan")},
        {"strength": 1.1},
        {"reason": "  "},
        {"relation_type": "bad"},
        {"extra": "bad"},
    ]:
        message.content = json.dumps({"edges": [edge | change]})
        with pytest.raises(ValidationError):
            provider.link_memories(source, [])


def test_fenced_link_json():
    from uuid import uuid4

    from app.services.llm import LinkMemoryContext

    client = Mock()
    mid = uuid4()
    message = SimpleNamespace(
        content='  ```json\n{"edges":[{"target_memory_id":"'
        + str(mid)
        + '","relation_type":"follow_up","strength":0.75,"reason":"ok"}]}\n```  '
    )
    client.chat.completions.create.return_value.choices = [SimpleNamespace(message=message)]
    source = LinkMemoryContext(
        memory_id=uuid4(), title="test", user_intent=None, tags=[], ai_summary=None
    )
    provider = OpenAICompatibleLLMProvider(client)
    assert provider.link_memories(source, []).edges[0].target_memory_id == mid
    message.content = message.content.replace("0.75", '"0.75"')
    with pytest.raises(ValidationError):
        provider.link_memories(source, [])


def test_link_reason_and_context_errors():
    from uuid import uuid4

    from app.services.llm import LinkMemoryContext, ProposedEdge

    with pytest.raises(ValidationError):
        ProposedEdge(
            target_memory_id=uuid4(), relation_type="follow_up", strength=0.9, reason="a" * 501
        )
    with pytest.raises(ValidationError) as exc:
        LinkMemoryContext.model_validate({"title": "private-note"})
    assert "private-note" not in str(exc.value)
