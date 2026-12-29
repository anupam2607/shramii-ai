from app.core.config import vid
from app.services.calls import turn
from scripts.export_traces import capture, flatten


def test_cancellation_negated(database):
    a = turn(vid(9))
    b = turn(vid(9), "respond", "1", after=a["event_id"])
    c = turn(vid(9), "respond", "I don’t want to cancel", after=b["event_id"])
    assert c["final_status"] == "clarifying"
    assert c["booking"] == a["booking"] and not c["replacement"]


def test_sdk_runs(database):
    good, bad = capture()
    assert good["outputs"]["final_status"] == "confirmed"
    assert "ProviderFailure" in bad["error"]
    assert {"calling", "detail", "decision", "schedule"} <= {r["name"] for r in flatten(good)}
    for root in [good, bad]:
        ids = {node["id"] for node in flatten(root)}
        for r in flatten(root):
            assert r["trace_id"] == root["id"]
            if r is not root:
                assert r["parent_run_id"] in ids
