"""Read live post-demo evidence. Keep the sample in the documentation directory."""

import csv

from bson import json_util

from app.core.config import ROOT, tomorrow, vid
from app.database.mongodb import mongo
from app.database.postgres import engine, rows
from app.services.scheduling_service import ROSTER


def save():
    out = ROOT / "docs"
    out.mkdir(exist_ok=True)
    with engine.connect() as db:
        schedule = rows(db, ROSTER, day=tomorrow())
    doc = mongo.agent_decisions.find_one({"visit_id": vid(7), "requires_human": True})
    if not doc or not schedule:
        raise SystemExit("Run the demo first")
    (out / "mongo_document.json").write_text(
        json_util.dumps(doc, indent=2, ensure_ascii=False), encoding="utf8"
    )
    with (out / "schedule.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(schedule[0]))
        writer.writeheader()
        writer.writerows(schedule)
    print("Exported", len(schedule), "reservations and MongoDB event", doc["_id"])


if __name__ == "__main__":
    save()
