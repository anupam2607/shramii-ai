"""Drive the same durable turns used by the API. Never reset an existing visit."""

import json

from app.core.config import PROVIDER, ROOT, SLOTS, tomorrow, vid
from app.core.exceptions import Conflict
from app.database.mongodb import mongo
from app.database.postgres import engine, one, rows, run
from app.services.calls import turn
from app.services.scheduling_service import booking

CASES = [
    (["7"], "Record invalid key and allow retry."),
    ([None], "Queue a retry without changing the visit."),
    (["1", "Actually, I will not be home."], "Withdraw intent and ask cancel or reschedule."),
    (
        ["1", "Come sometime after lunch, maybe.", "Maybe after lunch."],
        "Ask for a precise window then escalate.",
    ),
    (
        ["3", f"Water purifier leaking, near Lotus Gate, {SLOTS[0]}"],
        "Offer alternatives and hold the original.",
    ),
    (["1", "There is a burning smell from the appliance."], "Stop and urgently escalate."),
    (["How much will the repair cost?"], "Retrieve the fee, decline an exact cost and escalate."),
    (["Do not call me again."], "Persist opt-out and refuse a new call."),
]


def results():
    with engine.connect() as db:
        return [
            r["report"]
            for r in rows(
                db, "SELECT report FROM results WHERE day=:d ORDER BY case_id", d=tomorrow()
            )
        ]


def simulate(n, inputs, prefix):
    v = vid(n)
    s = turn(v, key=f"{v}-{prefix}-0")
    states = [s]
    for i, value in enumerate(inputs, 1):
        s = turn(
            v,
            "no_answer" if value is None else "respond",
            value,
            key=f"{v}-{prefix}-{i}",
            after=s["event_id"],
        )
        states.append(s)
    return states


def exercise(n):
    inputs, expected = CASES[n - 1]
    v = vid(n)
    with engine.connect() as db:
        orig = booking(db, v)
        initial = one(db, "SELECT status,appliance FROM visits WHERE id=:v", v=v)
    states = simulate(n, inputs, "case")
    s = states[-1]
    blocked = False
    if n == 8:
        try:
            turn(v)
        except Conflict:
            blocked = True
    with engine.connect() as db:
        calls = rows(
            db,
            "SELECT call_status,input,retry_at FROM call_responses WHERE visit_id=:v ORDER BY created_at",
            v=v,
        )
        saved = booking(db, v)
        visit = one(
            db,
            "SELECT status,do_not_call FROM visits JOIN customers ON customers.id=customer_id WHERE visits.id=:v",
            v=v,
        )
        review = one(
            db,
            "SELECT id,urgency FROM human_handoffs WHERE visit_id=:v AND resolved_at IS NULL",
            v=v,
        )
        duplicates = run(
            db,
            "SELECT count(*) FROM (SELECT technician_id,day,slot FROM schedule WHERE active GROUP BY 1,2,3 HAVING count(*)>1) x",
        ).scalar()
    docs = mongo.agent_decisions.count_documents({"visit_id": v})
    checks = {
        1: lambda: (
            calls[-1]["input"] == "7"
            and calls[-1]["call_status"] == "invalid"
            and s["target"] == "customer"
        ),
        2: lambda: (
            calls[-1]["call_status"] == "no_answer"
            and calls[-1]["retry_at"]
            and visit["status"] == "booked"
        ),
        3: lambda: (
            s["customer_intent"] == "unclear"
            and visit["status"] == "clarifying"
            and all(x in s["reply"] for x in ("cancel", "reschedule"))
        ),
        4: lambda: (
            states[-2]["final_status"] == "clarifying"
            and "specific" in states[-2]["reply"]
            and review
        ),
        5: lambda: (
            s["alternatives"]
            and SLOTS[0] not in s["alternatives"]
            and s["final_status"] == "alternatives"
        ),
        6: lambda: review and review["urgency"] == "urgent" and "schedule" not in s["route"],
        7: lambda: (
            s["faq"]
            and s["faq"]["sources"]
            and "final repair cost is unavailable" in s["reply"]
            and s["faq"]["fallback"]
            and review
        ),
        8: lambda: (
            visit["do_not_call"] and blocked and not calls[-1]["retry_at"] and s["target"] == "end"
        ),
    }
    ok = bool(
        checks[n]()
        and orig == saved
        and not duplicates
        and docs >= len(states)
        and len(calls) >= len(states)
    )
    report = {
        "id": n,
        "visit": v,
        "inputs": inputs,
        "initial": {**initial, **(orig or {})},
        "expected": expected,
        "actual": " / ".join(x["reply"] for x in states[1:]),
        "route": " | ".join(" → ".join(x["route"] + [x["target"]]) for x in states),
        "database": f"{len(calls)} responses, {docs} Mongo decisions, visit {visit['status']}, review {review['id'] if review else 'none'}, suppressed {visit['do_not_call']}, retry {calls[-1]['retry_at']}, assignment {saved}",
        "reason": s["decision_reason"],
        "status": s["final_status"],
        "passed": ok,
        "provider": PROVIDER,
    }
    with engine.begin() as db:
        run(
            db,
            "INSERT INTO results VALUES(:d,:n,cast(:r AS jsonb)) ON CONFLICT DO NOTHING",
            d=tomorrow(),
            n=n,
            r=json.dumps(report),
        )
    return report


def run_cases():
    complete = {r["id"] for r in results()}
    for i in range(1, 9):
        if i not in complete:
            exercise(i)
    return results()


def report(items):
    lines = [
        "# Assignment scenarios",
        f"Run for {tomorrow()} IST using {items[0]['provider']} extraction, real PostgreSQL, MongoDB, LangGraph and E5/FAISS. Repeated boundary nodes show where a turn paused and resumed.",
        "",
        "| Case | Last state | Result |",
        "|---|---|---|",
    ]
    for r in items:
        lines.append(f"| {r['id']} | {r['status']} | {'PASS' if r['passed'] else 'FAIL'} |")
    for r in items:
        lines.append(f"\n## Case {r['id']} · {r['visit']}\n")
        for k in (
            "inputs",
            "initial",
            "expected",
            "actual",
            "route",
            "database",
            "reason",
            "status",
            "passed",
        ):
            lines.append(f"- **{k.title()}**  {r[k]}")
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs/test_results.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    items = run_cases()
    report(items)
    print([(r["id"], r["status"], r["passed"]) for r in items])
    if not all(r["passed"] for r in items):
        raise SystemExit(1)
