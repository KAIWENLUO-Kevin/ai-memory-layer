from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.database_url.get_secret_value(),
    pool_pre_ping=True,
    hide_parameters=True,
    connect_args={"connect_timeout": 5},
)
SessionLocal = sessionmaker(engine)


def get_session():
    with SessionLocal() as session:
        yield session


def verify_embedding_dim(conn_or_session):
    from sqlalchemy import text

    actual = conn_or_session.scalar(
        text("""
        SELECT atttypmod FROM pg_attribute
        WHERE attrelid = to_regclass('memory_chunks') AND attname = 'embedding' AND NOT attisdropped
    """)
    )
    if actual != settings.embedding_dim:
        raise RuntimeError(
            f"memory_chunks.embedding dimension {actual} differs from configured {settings.embedding_dim}"
        )
