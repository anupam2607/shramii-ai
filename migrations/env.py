from alembic import context

from app.core.config import SCHEMA
from app.database.postgres import create_schema, engine

create_schema()
with engine.connect() as connection:
    context.configure(connection=connection, version_table_schema=SCHEMA)
    with context.begin_transaction():
        context.run_migrations()
