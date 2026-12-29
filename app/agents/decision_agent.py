from app.graph.state import respond, review
from app.services.scheduling_service import allocate


def decision(db, s):
    if s["requires_human"] or s["urgency"] == "urgent":
        return review(s, "Human clearance required.")
    if s["do_not_call"] and s["customer_intent"] != "cancel":
        return respond(s, "Calls stopped.", "opted_out", "Calling consent withdrawn.", "end")
    return dict(s, target="schedule")


def schedule(db, s):
    result = allocate(db, s)
    reason = result["reason"]
    if "alternatives" in result:
        opts = result["alternatives"]
        s.update(alternatives=opts, clarifications=s["clarifications"] + 1)
        if not opts or s["clarifications"] > 3:
            return review(s, reason + " No agreed alternative.")
        return respond(
            s,
            reason + " Your booking is held. Choose " + " or ".join(opts) + ".",
            "alternatives",
            reason,
        )
    status = result["status"]
    msg = "Your visit is " + status + "."
    if status != "cancelled":
        msg += " Window " + s["preferred_time_slot"] + "."
    if s["do_not_call"]:
        msg += " Calls stopped."
    return respond(
        s,
        msg,
        status,
        reason + (" Calling consent withdrawn." if s["do_not_call"] else ""),
        "end",
        alternatives=[],
        replacement=result["replacement"],
    )
