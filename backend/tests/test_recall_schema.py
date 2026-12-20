from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from alembic import command
from app.models import FeedbackAction, MemoryItem, RawCapture, RecallEvent


def test_003_round_trip_and_actions(db):
    config = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
    config.attributes.update(connection=db, schema=db.scalar(text("select current_schema()")))
    raw, mid, eid = uuid4(), uuid4(), uuid4()
    db.execute(
        RawCapture.__table__.insert().values(
            id=raw, source_type="web_note", raw_content="x", content_hash="x"
        )
    )
    db.execute(MemoryItem.__table__.insert().values(id=mid, raw_capture_id=raw, title="x"))
    event = RecallEvent.__table__.insert().values(
        memory_id=mid,
        surface="daily_home",
        rank_position=1,
        reason_text="x",
        evidence_memory_ids=[],
    )
    feedback = FeedbackAction.__table__.insert().values(memory_id=mid, action="open")
    db.execute(event.values(id=eid))
    db.execute(feedback.values(recall_event_id=eid))
    command.downgrade(config, "002")
    assert db.scalar(text("select version_num from alembic_version")) == "002"
    command.upgrade(config, "head")
    for table, suffix in [
        ("memory_items", "recall_candidates"),
        ("recall_events", "surface_shown"),
        ("feedback_actions", "memory_created"),
    ]:
        assert f"ix_{table}_{suffix}" in {i["name"] for i in inspect(db).get_indexes(table)}
    for statement, name in [
        (event.values(surface="other"), "ck_recall_surface"),
        (event.values(rank_position=0), "ck_recall_rank_positive"),
        (feedback.values(action="other"), "ck_feedback_action"),
        (feedback.values(action="snooze"), "ck_feedback_snooze_until"),
        (feedback.values(snooze_until=text("now()")), "ck_feedback_snooze_until"),
    ]:
        with pytest.raises(IntegrityError, match=name), db.begin_nested():
            db.execute(statement)
    assert db.scalar(select(FeedbackAction.recall_event_id)) == eid
    db.execute(RecallEvent.__table__.delete())
    assert db.execute(select(FeedbackAction.recall_event_id)).one() == (None,)
    db.execute(event)
    db.execute(MemoryItem.__table__.delete())
    assert not db.scalar(select(FeedbackAction.id))
    assert not db.scalar(select(RecallEvent.id))
