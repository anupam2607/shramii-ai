"""Additional independent journeys on their own fixture namespace."""

from app.core.config import SLOTS, vid
from app.database.mongodb import mongo
from app.database.postgres import run
from app.services.calls import turn
from app.services.llm_service import ProviderFailure


def reply(state, text):
    return turn(state["visit_id"], "respond", text, after=state["event_id"])


def test_question_resumes_and_partial_details(database):
    s = reply(turn(vid(1)), "1")
    s = reply(s, "What are your service hours?")
    assert s["faq"]["sources"] and s["target"] == "customer"
    s = reply(s, "Fridge not cooling")
    assert set(s["validation_errors"]) == {"landmark", "preferred_time"}
    s = reply(s, "Near City Park")
    assert s["validation_errors"] == ["preferred_time"]
    s = reply(s, SLOTS[0])
    assert s["final_status"] == "confirmed"
    assert (
        mongo.extracted_details.find_one({"_id": s["event_id"]})["details"]["problem"]
        == "Not cooling"
    )


def test_stop_during_review(database):
    h = reply(turn(vid(2)), "Burning smell!")
    s = reply(h, "Do not call again")
    assert s["do_not_call"] and not s["requires_human"] and s["booking"] == h["booking"]
    with database.connect() as db:
        assert (
            run(
                db,
                "SELECT count(*) FROM human_handoffs WHERE visit_id=:v AND resolved_at IS NULL",
                v=vid(2),
            ).scalar()
            == 0
        )


def test_cancel_and_stop(database):
    s = reply(reply(turn(vid(3)), "1"), "Please cancel my visit and do not call me again")
    assert s["appointment_status"] == "cancelled" and s["do_not_call"] and s["booking"] is None


def test_llm_failure_hands_off(database, monkeypatch):
    from app.agents import detail_agent

    def broken(*args):
        raise ProviderFailure("Model failed twice (TimeoutError)")

    monkeypatch.setattr(detail_agent, "extract", broken)
    s = reply(reply(turn(vid(4)), "1"), "Microwave not heating near Gate, 11 to 13")
    assert (
        s["target"] == "human"
        and "TimeoutError" in s["handoff_reason"]
        and s["booking"] == s["original_booking"]
    )


def test_multilingual_turn(database):
    a = reply(turn(vid(9)), "1")
    b = reply(a, "फ्रिज ठंडा नहीं हो रहा, घर मंदिर के पास है, " + SLOTS[3])
    assert b["appointment_status"] == "confirmed" and b["extracted_details"]["language"] == "hi"
    assert (
        mongo.call_transcripts.find_one({"_id": b["event_id"]})["messages"][-2]["text"]
        == b["input"]
    )
