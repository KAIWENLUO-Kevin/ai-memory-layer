from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.models import IngestionJob, MemoryItem, RawCapture

PATH = "/api/v1"
NOTE = {"source_type": "web_note", "raw_content": "正文"}


def test_health_and_unknown_id(client):
    assert client.get(f"{PATH}/health").json()["database"] == "ok"
    url = f"{PATH}/memories/{uuid4()}"
    assert client.get(url).status_code == 404
    assert client.post(url + "/retry").status_code == 404


@pytest.mark.parametrize("value", ["", "   \n", None])
def test_empty_content(client, value):
    assert client.post(f"{PATH}/captures", json={**NOTE, "raw_content": value}).status_code == 422


def test_capture_dedup_and_archive(client, session):
    url = f"{PATH}/captures"
    first = client.post(url, json=NOTE)
    assert first.status_code == 202
    data = first.json()
    assert not data["deduplicated"]
    for intent in [" original ", "changed"]:
        repeat = client.post(url, json={**NOTE, "user_intent": intent})
        assert repeat.status_code == 200
        assert repeat.json() == {**data, "deduplicated": True}
    memory = session.get(MemoryItem, UUID(data["memory_id"]))
    assert memory.user_intent == " original "
    assert memory.processing_status == "pending" and memory.consumption_status == "inbox"
    for table in (RawCapture, MemoryItem, IngestionJob):
        assert session.scalar(select(func.count()).select_from(table)) == 1
    memory.consumption_status = "archived"
    session.commit()
    fresh = client.post(url, json=NOTE)
    assert fresh.status_code == 202 and fresh.json()["memory_id"] != data["memory_id"]
    assert session.scalar(select(func.count()).select_from(RawCapture)) == 2


def test_list_detail_and_retry(client):
    ids = [
        client.post(f"{PATH}/captures", json={**NOTE, "raw_content": body}).json()
        for body in ["one", "two"]
    ]
    url = f"{PATH}/memories"
    assert client.get(url + "?limit=1&offset=1").json()[0]["id"] == ids[0]["memory_id"]
    assert client.get(url + "?consumption_status=archived").json() == []
    assert client.get(url + "?processing_status=ready").json() == []
    detail = url + "/" + ids[1]["memory_id"]
    job = client.get(detail).json()["ingestion_job"]
    assert job["id"] == ids[1]["job_id"] and job["status"] == "queued"
    assert client.post(detail + "/retry").status_code == 409


def test_concurrent_captures_share_job(client):
    from concurrent.futures import ThreadPoolExecutor

    def send(_):
        return client.post(f"{PATH}/captures", json=NOTE)

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(send, range(4)))
    assert sorted(r.status_code for r in responses) == [200, 200, 200, 202]
    assert len({r.json()["job_id"] for r in responses}) == 1


def test_enqueue_failure_rolls_back_capture(client, session):
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    session.execute(text("ALTER TABLE ingestion_jobs ADD CHECK (status <> 'queued')"))
    session.commit()
    with pytest.raises(IntegrityError):
        client.post(f"{PATH}/captures", json=NOTE)
    for table in (RawCapture, MemoryItem, IngestionJob):
        assert session.scalar(select(func.count()).select_from(table)) == 0


def test_capture_boundaries_and_offset(client):
    url = f"{PATH}/captures"
    fields = {
        "raw_content": "字" * 500_000,
        "raw_title": "t" * 512,
        "user_intent": "i" * 2000,
        "source_url": "https://example.org/".ljust(2048, "x"),
    }
    for key, value in fields.items():
        assert client.post(url, json={**NOTE, key: value + "x"}).status_code == 422
    assert client.post(url, json={**NOTE, **fields}).status_code == 202
    assert client.get(f"{PATH}/memories?offset=100000").status_code == 200
    assert client.get(f"{PATH}/memories?offset=100001").status_code == 422


def test_url_schemes_and_hosts(client):
    url = f"{PATH}/captures"
    for invalid in [
        "javascript:alert(1)",
        "data:text/html,x",
        "ftp://host",
        "/note",
        "http://",
        "https:///no-host",
        "http://:80/",
        "https://bad host/",
    ]:
        assert client.post(url, json={**NOTE, "source_url": invalid}).status_code == 422
    assert (
        client.post(url, json={**NOTE, "source_url": "http://localhost:8080/"}).status_code == 202
    )


def test_reject_nul_in_text_or_nested_metadata(client):
    url = f"{PATH}/captures"
    for key in ["raw_content", "raw_title", "user_intent", "source_url"]:
        assert client.post(url, json={**NOTE, key: "https://example.org/a\x00b"}).status_code == 422
    for nested in [{"list": [{"bad\x00key": 1}]}, {"list": [{"key": "val\x00ue"}]}]:
        assert client.post(url, json={**NOTE, "metadata": nested}).status_code == 422


def test_crlf_title_and_whitespace_backfill(client):
    url = f"{PATH}/captures"
    note = {**NOTE, "raw_content": "  Heading  \r\nbody"}
    mid = client.post(url, json=note).json()["memory_id"]
    for intent in [" \n ", "  keep me  "]:
        assert client.post(url, json={**note, "user_intent": intent}).status_code == 200
        item = client.get(f"{PATH}/memories/{mid}").json()
        assert item["title"] == "Heading"
        assert item["user_intent"] == (intent if intent.strip() else None)
