import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

LOCAL = ["http://localhost:3000", "http://127.0.0.1:3000"]
EXT = "chrome-extension://" + "a" * 32


@pytest.mark.parametrize(
    "origin,explicit,allowed",
    [
        (LOCAL[0], False, True),
        (LOCAL[1], False, True),
        (EXT, True, True),
        (EXT, False, False),
        ("https://evil.example.com", False, False),
        ("http://localhost:3001", False, False),
    ],
)
def test_cors(origin, explicit, allowed):
    config = (
        Settings(_env_file=None, cors_allow_origins=[EXT]) if explicit else Settings(_env_file=None)
    )
    assert config.cors_allow_origins == ([EXT] if explicit else LOCAL)
    with TestClient(create_app(config), headers={"Origin": origin}) as client:
        pre = client.options(
            "/api/v1/captures",
            headers={
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        actual = client.get("/openapi.json")
        assert pre.status_code == (200 if allowed else 400)
        assert actual.status_code == 200
        for response in (pre, actual):
            assert response.headers.get("access-control-allow-origin") == (
                origin if allowed else None
            )
            assert "access-control-allow-credentials" not in response.headers


@pytest.mark.parametrize(
    "bad",
    [
        "*",
        "https://*.test",
        "file://localhost",
        "https://a/",
        "http://a?",
        "http://a#x",
        "http://foo@host",
        EXT + "q",
        "https://a:65536",
        "http://",
        "https://bad host",
        "http://a:",
        "https://-a",
        "http://999.1.1.1",
    ],
)
def test_invalid(bad):
    with pytest.raises(ValueError):
        Settings(cors_allow_origins=[bad])


def test_env(monkeypatch):
    for raw in (
        " http://localhost:3000, , http://127.0.0.1:3000,",
        '[" http://localhost:3000 ", "", "http://127.0.0.1:3000"]',
    ):
        monkeypatch.setenv("CORS_ALLOW_ORIGINS", raw)
        assert Settings().cors_allow_origins == LOCAL
