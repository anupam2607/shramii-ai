from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from pymongo.errors import AutoReconnect
from sqlalchemy.exc import IntegrityError

from app.core.config import SLOTS, tomorrow, vid
from app.database.mongodb import flush, mongo
from app.database.postgres import run
from app.main import app
from app.services.calls import turn
from app.services.scheduling_service import refill, reserve, roster

client = TestClient(app)


def test_seed_count(database):
    with database.connect() as db:
        assert len(roster(db)) == 10
        assert run(db, "SELECT count(*) FROM customers").scalar() == 14
        assert run(db, "SELECT count(*) FROM technicians").scalar() == 3
        assert run(db, "SELECT count(*) FROM waiting_list").scalar() == 4


def test_concurrent(database):
    barrier = Barrier(2)

    # Both synthetic claims target one real free technician slot.
    def race(i):
        try:
            with database.begin() as db:
                run(
                    db,
                    "INSERT INTO visits(id,customer_id,day,appliance) VALUES(:v,:c,:day,'refrigerator')",
                    v=f"race{i}",
                    c=f"C{11 + i}",
                    day=tomorrow(),
                )
                barrier.wait(timeout=10)
                reserve(
                    db,
                    f"race{i}",
                    tomorrow(),
                    "refrigerator",
                    {"technician_id": "T02", "slot": SLOTS[3]},
                    "Contention test",
                )
            return True
        except IntegrityError as e:
            assert e.orig.diag.constraint_name == "active_technician_slot"
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(race, range(2))) == [False, True]
    with database.begin() as db:
        run(db, "DELETE FROM schedule WHERE visit_id IN ('race0','race1')")
        run(db, "DELETE FROM visits WHERE id IN ('race0','race1')")


def test_skill(database):
    with pytest.raises(IntegrityError), database.begin() as db:
        run(db, "UPDATE schedule SET active=false WHERE visit_id=:v", v=vid(3))
        reserve(
            db,
            vid(3),
            tomorrow(),
            "air conditioner",
            {"technician_id": "T02", "slot": SLOTS[3]},
            "Unqualified",
        )


def test_empty(database):
    with database.connect() as db:
        run(db, "DELETE FROM waiting_list")
        assert refill(db, tomorrow(), {"technician_id": "T03", "slot": SLOTS[3]}) is None


def test_replay_and_manual(database):
    v = vid(9)
    req = {"visit_id": v, "event_id": "replay"}
    a = client.post("/calls/start", json=req).json()
    assert client.post("/calls/start", json=req).json() == a
    req.update(after=a["event_id"], event_id="fire", text="burning smell")
    b = client.post("/calls/respond", json=req).json()
    assert b["target"] == "human"
    assert client.post("/calls/respond", json=req).json() == b
    assert client.post("/calls/respond", json={**req, "event_id": "late"}).status_code == 409
    url = f"/handoffs/{b['handoff_id']}/resolve"
    resolved = client.post(url, json={"action": "keep", "event_id": "manual"}).json()
    assert resolved["final_status"] == "reviewed" and resolved["route"] == ["human"]
    assert client.post(url, json={"action": "keep", "event_id": "manual"}).json() == resolved
    assert client.post(url, json={"action": "cancel"}).status_code == 409
    assert mongo.agent_decisions.count_documents({"visit_id": v, "requires_human": True}) == 1


def test_transaction_rollback(database, monkeypatch):
    from app.services import calls

    v = vid(9)
    start = turn(v)

    def broken(*args):
        raise RuntimeError("injected SQL write failure")

    with monkeypatch.context() as m:
        m.setattr(calls, "persist", broken)
        with pytest.raises(RuntimeError):
            turn(v, "respond", "2", after=start["event_id"])
    with database.connect() as db:
        assert run(db, "SELECT status FROM visits WHERE id=:v", v=v).scalar() != "cancelled"
    b = turn(v, "respond", "1", after=start["event_id"])
    c = turn(v, "respond", "Fridge not cooling, near Gate, " + SLOTS[3], after=b["event_id"])
    assert c["final_status"] == "confirmed"


def test_outbox(database, monkeypatch):
    from app.database import mongodb

    def offline(*args):
        raise AutoReconnect()

    with monkeypatch.context() as m:
        m.setattr(mongodb, "deliver", offline)
        a = turn(vid(9))
    assert not mongo.agent_decisions.find_one({"_id": a["event_id"]})
    flush()
    flush()
    assert mongo.call_transcripts.count_documents({"_id": a["event_id"]}) == 1
    b = turn(vid(9), "respond", "1", after=a["event_id"])
    c = turn(vid(9), "respond", "Fridge not cooling, near Gate, " + SLOTS[3], after=b["event_id"])
    assert c["final_status"] == "confirmed"


def test_move(database):
    a = turn(vid(5))
    b = turn(vid(5), "respond", "1", after=a["event_id"])
    c = turn(
        vid(5),
        "respond",
        "Reschedule please, purifier leaking, near Gate, " + SLOTS[0],
        after=b["event_id"],
    )
    assert c["final_status"] == "alternatives" and c["booking"] == a["booking"]
    d = turn(vid(5), "respond", c["alternatives"][0], after=c["event_id"])
    assert d["final_status"] == "rescheduled" and d["booking"]["slot"] == c["alternatives"][0]


def test_waiting(database):
    v = vid(10)
    a = turn(v)
    b = turn(v, "respond", "1", after=a["event_id"])
    c = turn(v, "respond", "cancel", key="cancel", after=b["event_id"])
    assert c["replacement"]["visit"].endswith("W02")
    assert turn(v, "respond", "cancel", key="cancel", after=b["event_id"]) == c
    with database.connect() as db:
        assert (
            run(db, "SELECT count(*) FROM schedule WHERE visit_id=:v AND active", v=v).scalar() == 0
        )
        assert len(roster(db)) == 10


def test_repeated_optout(database):
    v = vid(9)
    a = turn(v)
    b = turn(v, "no_answer", after=a["event_id"])
    c = turn(v, "respond", "Do not call me again", key="stop", after=b["event_id"])
    assert turn(v, "respond", "Do not call me again", key="stop", after=b["event_id"]) == c
    assert client.post("/calls/start", json={"visit_id": v}).status_code == 409
    with database.connect() as db:
        assert (
            run(
                db,
                "SELECT count(*) FROM call_responses WHERE visit_id=:v AND retry_at IS NOT NULL",
                v=v,
            ).scalar()
            == 0
        )


def test_api(database):
    for path in (
        "health",
        "customers",
        "visits",
        "technicians",
        "waiting-list",
        "handoffs",
        "logs",
        "demo/results",
        "schedule/tomorrow",
        "evidence",
        "openapi.json",
        "docs",
    ):
        assert client.get("/" + path).status_code == 200
    assert client.post("/calls/start", json={}).status_code == 422
    assert client.post("/schedule/generate").status_code == 200
    assert client.post("/demo/seed").json()["reservations"] == 10
