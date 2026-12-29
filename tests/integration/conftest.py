import pytest


@pytest.fixture(autouse=True)
def clean_fixtures(database):
    from app.core.config import SCHEMA
    from app.database.mongodb import mongo
    from app.database.postgres import run
    from scripts.seed_database import seed

    yield
    assert SCHEMA.startswith("test_") and mongo.name == "shramii_" + SCHEMA
    with database.begin() as db:
        run(
            db,
            "TRUNCATE customers, technicians, results, checkpoints, checkpoint_blobs, checkpoint_writes CASCADE",
        )
    for collection in ("agent_decisions", "extracted_details", "call_transcripts"):
        mongo[collection].delete_many({})
    seed()
