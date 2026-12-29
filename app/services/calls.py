import json
from datetime import datetime, timedelta
from uuid import uuid4

from langgraph.types import Command
from langsmith import get_current_run_tree, traceable

from app.core.config import IST, MINUTES, tomorrow
from app.core.exceptions import Conflict, Missing
from app.database.mongodb import flush
from app.database.postgres import engine, one, run
from app.graph.workflow import build
from app.services.scheduling_service import booking
from app.services.validation_service import signals


def initial(v, seat):
    return {
        "thread_id": v["id"],
        "visit_id": v["id"],
        "customer_id": v["customer_id"],
        "appliance": v["appliance"],
        "original_booking": seat,
        "assigned_technician": seat["technician_id"] if seat else None,
        "customer_intent": "unknown",
        "conversation_history": [],
        "validation_errors": [],
        "retry_count": 0,
        "clarifications": 0,
        "urgency": "normal",
        "requires_human": False,
        "do_not_call": False,
        "handoff_reason": None,
        "handoff_id": None,
        "resolution": None,
        "route": [],
        "kind": "start",
        "input": None,
        "dtmf_input": None,
        "stage": "key",
        "alternatives": [],
        "preferred_time_slot": None,
        "extracted_details": {},
        "faq": None,
        "replacement": None,
    }


def persist(db, s, v, request, key):
    visit = v["id"]
    now = datetime.now(IST)
    due = now + timedelta(minutes=MINUTES) if s["final_status"] == "retry_pending" else None
    run(
        db,
        "UPDATE call_responses SET retry_at=NULL WHERE visit_id=:v AND retry_at IS NOT NULL",
        v=visit,
    )
    if s["do_not_call"]:
        run(db, "UPDATE customers SET do_not_call=true WHERE id=:c", c=v["customer_id"])
        run(
            db,
            """UPDATE call_responses SET retry_at=NULL WHERE retry_at IS NOT NULL AND
        visit_id IN (SELECT id FROM visits WHERE customer_id=:c)""",
            c=v["customer_id"],
        )
    if s["kind"] == "resolve" or s["do_not_call"]:
        run(
            db,
            "UPDATE human_handoffs SET resolved_at=now(),resolution=:r WHERE visit_id=:v AND resolved_at IS NULL",
            v=visit,
            r=s["resolution"] or "contact stopped",
        )
    if s["requires_human"] and not s["do_not_call"]:
        s["handoff_id"] = run(
            db,
            """INSERT INTO human_handoffs(visit_id,thread_id,reason,urgency)
            VALUES(:v,:v,:why,:urgency) RETURNING id""",
            v=visit,
            why=s["handoff_reason"],
            urgency=s["urgency"],
        ).scalar_one()
        run(db, "UPDATE visits SET status='review' WHERE id=:v", v=visit)
    elif s["final_status"] in ("clarifying", "alternatives") or (
        s["customer_intent"] == "unclear" and s["final_status"] != "reviewed"
    ):
        run(db, "UPDATE visits SET status='clarifying' WHERE id=:v", v=visit)
    elif s["final_status"] == "reviewed" or (
        v["status"] == "review" and s["final_status"] != "cancelled"
    ):
        run(db, "UPDATE visits SET status='booked' WHERE id=:v", v=visit)
    seat = booking(db, visit)
    tree = get_current_run_tree()
    s.update(
        appointment_status=run(db, "SELECT status FROM visits WHERE id=:v", v=visit).scalar_one(),
        assignment_status=(
            "held"
            if s["requires_human"] or s["final_status"] in ("clarifying", "alternatives")
            else "assigned"
        )
        if seat
        else "unassigned",
        assigned_technician=seat["technician_id"] if seat else None,
        booking=seat,
        event_id=key,
        retry_at=due.isoformat() if due else None,
        trace_id=str(tree.trace_id) if tree else None,
    )
    run(
        db,
        """INSERT INTO call_responses(event_id,visit_id,thread_id,kind,input,call_status,intent,reason,retry_at)
        VALUES(:event_id,:visit_id,:thread_id,:kind,:input,:call_status,:customer_intent,:decision_reason,:due)""",
        **s,
        due=due,
    )
    run(
        db,
        """INSERT INTO events(event_id,visit_id,request,payload) VALUES(:k,:v,cast(:req AS jsonb),cast(:s AS jsonb))""",
        k=key,
        v=visit,
        req=json.dumps(request),
        s=json.dumps(s),
    )


@traceable(name="repair turn")
def turn(visit, kind="start", text=None, key=None, after=None, handoff=None):
    key = key or str(uuid4())
    request = {"visit": visit, "kind": kind, "text": text, "after": after, "handoff": handoff}
    with engine.begin() as db:
        # The saver and the application share the SAME psycopg transaction.
        v = one(
            db,
            """SELECT v.*,c.do_not_call FROM visits v JOIN customers c ON c.id=v.customer_id
            WHERE v.id=:id AND v.day=:day FOR UPDATE OF c,v""",
            id=visit,
            day=tomorrow(),
        )
        if not v:
            raise Missing("Visit is not booked for tomorrow.")
        prior = one(db, "SELECT request,payload FROM events WHERE event_id=:k", k=key)
        if prior:
            if prior["request"] != request:
                raise Conflict("Event ID reused for a different request.")
            return prior["payload"]
        opt = signals(text or "")[0] and kind == "respond"
        if v["do_not_call"]:
            raise Conflict("Calls suppressed by customer opt-out.")
        if v["status"] == "cancelled" and not opt:
            raise Conflict("Visit already cancelled.")
        graph = build(db)
        cfg = {"configurable": {"thread_id": visit}, "recursion_limit": 12}
        snapshot = graph.get_state(cfg)
        pending = snapshot.next
        latest = run(
            db,
            "SELECT event_id FROM events WHERE visit_id=:v ORDER BY created_at DESC LIMIT 1",
            v=visit,
        ).scalar()
        if kind == "start":
            if pending:
                raise Conflict("Call already in progress. Continue the existing session.")
            action = initial(v, booking(db, visit))
        else:
            if kind == "resolve":
                current = one(
                    db,
                    "SELECT id FROM human_handoffs WHERE visit_id=:v AND resolved_at IS NULL",
                    v=visit,
                )
                if not current or handoff != current["id"] or "human" not in pending:
                    raise Conflict("Review is no longer open.")
            elif not opt and (after != latest or "customer" not in pending):
                raise Conflict("Stale or unexpected response. Refresh this visit.")
            action = Command(resume={"kind": kind, "input": text})
            if opt and not pending:
                action = dict(
                    initial(v, booking(db, visit)),
                    kind=kind,
                    input=text,
                    conversation_history=[{"role": "customer", "text": text}],
                )
        result = graph.invoke(action, cfg, durability="sync")
        s = {k: value for k, value in result.items() if not k.startswith("__")}
        if opt:
            s.update(requires_human=False, handoff_reason=None)
        if kind == "resolve":
            s["handoff_id"] = handoff
        persist(db, s, v, request, key)
    flush()
    return s
