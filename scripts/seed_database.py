import json

from langgraph.checkpoint.postgres import PostgresSaver

from app.core.config import ROOT, SLOTS, tomorrow, vid
from app.database.mongodb import indexes
from app.database.postgres import engine, rows, run


def load(name):
    return json.loads((ROOT / "data" / (name + ".json")).read_text(encoding="utf8"))


def seed():
    day = tomorrow()
    # setup includes concurrent indexes which need autocommit.
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        PostgresSaver(c.connection.driver_connection).setup()
    with engine.begin() as db:

        def add(table, columns, **values):
            cols = columns.split()
            run(
                db,
                f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join(':' + col for col in cols)}) ON CONFLICT DO NOTHING",
                **values,
            )

        old = [r["slot"] for r in rows(db, "SELECT slot FROM slot_config ORDER BY starts")]
        if old and old != SLOTS:
            raise ValueError("Use a fresh schema for a different slot configuration")
        for slot in SLOTS:
            a, b = slot.split("-")
            add("slot_config", "slot starts ends", slot=slot, starts=a, ends=b)
        for c in load("mock_customers"):
            add("customers", "id name phone address", **c)
        for t in load("technicians"):
            add("technicians", "id name", id=t["id"], name=t["name"])
            for skill in t["skills"]:
                add(
                    "technician_skills",
                    "technician_id appliance",
                    technician_id=t["id"],
                    appliance=skill,
                )
            for idx in t["available"]:
                add(
                    "technician_availability",
                    "technician_id day slot",
                    technician_id=t["id"],
                    day=day,
                    slot=SLOTS[idx],
                )
        for n, v in enumerate(load("mock_visits"), 1):
            new = run(
                db,
                "INSERT INTO visits(id,customer_id,day,appliance) VALUES(:id,:customer,:day,:appliance) ON CONFLICT DO NOTHING RETURNING id",
                id=vid(n),
                day=day,
                **v,
            ).scalar()
            if new:
                add(
                    "schedule",
                    "technician_id day slot visit_id appliance reason",
                    technician_id=v["technician"],
                    day=day,
                    slot=SLOTS[v["slot"]],
                    visit_id=new,
                    appliance=v["appliance"],
                    reason="Original booking with a qualified technician.",
                )
        for w in load("waiting_list"):
            add(
                "waiting_list",
                "customer_id day rank appliance accepted_slots",
                customer_id=w["customer"],
                day=day,
                rank=w["rank"],
                appliance=w["appliance"],
                accepted_slots=[SLOTS[i] for i in w["accepted_slots"]],
            )
    indexes()
    print(f"Fixtures ready for {day} IST")


if __name__ == "__main__":
    seed()
