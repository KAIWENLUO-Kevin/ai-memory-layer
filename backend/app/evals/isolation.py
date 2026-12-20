from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from sqlalchemy.schema import CreateSchema, DropSchema

from alembic import command
from app.core.db import engine


@contextmanager
def isolated_schema():
    """Keep extension creation, migrations and test data in one uncommitted transaction."""
    schema = f"eval_{uuid4().hex}"
    with engine.connect() as conn:
        try:
            conn.execute(CreateSchema(schema))
            conn.exec_driver_sql(f"SET LOCAL search_path TO {schema}, public")
            config = Config(Path(__file__).resolve().parents[2] / "alembic.ini")
            config.attributes.update(connection=conn, schema=schema)
            with conn.begin_nested():
                command.upgrade(config, "head")
            yield conn
        finally:
            if not conn.invalidated:
                conn.rollback()
                # Normally CREATE SCHEMA has already rolled back.
                conn.execute(DropSchema(schema, cascade=True, if_exists=True))
                conn.commit()
