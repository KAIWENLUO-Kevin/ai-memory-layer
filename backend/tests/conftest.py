from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from alembic import command
from app.core.db import engine


@pytest.fixture
def test_engine():
    schema = f"test_{uuid4().hex}"
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    isolated = create_engine(
        engine.url, hide_parameters=True, connect_args={"options": f"-csearch_path={schema},public"}
    )
    try:
        with isolated.begin() as conn:
            config = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
            config.attributes.update(connection=conn, schema=schema)
            command.upgrade(config, "head")
        yield isolated
    finally:
        isolated.dispose()
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))


@pytest.fixture
def db(test_engine):
    with test_engine.connect() as conn, conn.begin() as transaction:
        yield conn
        transaction.rollback()


@pytest.fixture
def session(test_engine):
    with Session(test_engine) as session:
        yield session


@pytest.fixture
def client(test_engine):
    from fastapi.testclient import TestClient

    from app.core.db import get_session
    from app.main import app

    def override():
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session)
