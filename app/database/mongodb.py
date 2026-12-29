import logging
import os

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.core.config import SCHEMA
from app.database.postgres import engine, rows, run

mongo = MongoClient(
    os.getenv("MONGO_URI", "mongodb://127.0.0.1:57017"),
    serverSelectionTimeoutMS=2200,
    connectTimeoutMS=2200,
    socketTimeoutMS=4000,
)[f"shramii_{SCHEMA}"]


def indexes():
    for name in ("call_transcripts", "extracted_details", "agent_decisions"):
        mongo[name].create_index([("visit_id", 1), ("created_at", -1)])
        mongo[name].create_index("thread_id")
    mongo.agent_decisions.create_index([("requires_human", 1), ("urgency", 1)])


def deliver(event):
    s = event["payload"]
    base = {k: s[k] for k in ("visit_id", "thread_id", "customer_id", "trace_id")}
    base.update(_id=event["event_id"], created_at=event["created_at"])

    def write(name, **fields):
        mongo[name].replace_one({"_id": base["_id"]}, {**base, **fields}, upsert=True)

    write("call_transcripts", messages=s["conversation_history"])
    write(
        "extracted_details",
        raw=s.get("input"),
        details=s.get("extracted_details"),
        errors=s["validation_errors"],
    )
    write(
        "agent_decisions",
        **{
            k: s.get(k)
            for k in (
                "route",
                "requires_human",
                "handoff_reason",
                "decision_reason",
                "final_status",
                "urgency",
                "resolution",
                "faq",
                "assigned_technician",
                "handoff_id",
            )
        },
    )


def flush():
    with engine.begin() as db:
        for event in rows(
            db,
            "SELECT * FROM events WHERE NOT delivered ORDER BY created_at LIMIT 100 FOR UPDATE SKIP LOCKED",
        ):
            try:
                deliver(event)
            except PyMongoError as e:
                logging.getLogger(__name__).warning("document_pending %s", type(e).__name__)
                break
            run(db, "UPDATE events SET delivered=true WHERE event_id=:id", id=event["event_id"])


if __name__ == "__main__":
    indexes()
    flush()
