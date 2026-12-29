import os
from uuid import uuid4

import pytest
from dotenv import load_dotenv

load_dotenv()

# Never use an operator's existing bookings or send test telemetry.
os.environ.update(
    APP_SCHEMA="test_" + uuid4().hex[:12], LLM_PROVIDER="offline", LANGSMITH_TRACING="false"
)


@pytest.fixture(scope="session")
def database():
    from alembic import command
    from alembic.config import Config

    from app.core.config import SCHEMA
    from app.database.mongodb import mongo
    from app.database.postgres import engine, run
    from scripts.seed_database import seed

    assert SCHEMA.startswith("test_") and len(SCHEMA) == 17
    command.upgrade(Config("alembic.ini"), "head")
    seed()
    seed()
    yield engine
    # The generated namespace is unique to this pytest invocation.
    assert SCHEMA == os.environ["APP_SCHEMA"] and mongo.name == "shramii_" + SCHEMA
    mongo.client.drop_database(mongo.name)
    with engine.begin() as db:
        run(db, f'DROP SCHEMA "{SCHEMA}" CASCADE')
