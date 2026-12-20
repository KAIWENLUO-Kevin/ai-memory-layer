from alembic import context
from app.core.db import engine
from app.models import Base


def migrate(**options):
    context.configure(target_metadata=Base.metadata, **options)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    migrate(url=engine.url, literal_binds=True)
elif "connection" in context.config.attributes:
    migrate(
        connection=context.config.attributes["connection"],
        version_table_schema=context.config.attributes["schema"],
    )
else:
    with engine.connect() as connection:
        migrate(connection=connection)
