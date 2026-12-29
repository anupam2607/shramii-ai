from app.agents.calling_agent import ASK
from app.graph.state import respond, review
from app.services.llm_service import ProviderFailure
from app.services.validation_service import extract


def detail(s):
    if s["input"] in ("1", "3"):
        prefix = (
            "Thanks for confirming. "
            if s["input"] == "1"
            else "We'll keep the booking while we look. "
        )
        return respond(s, prefix + ASK, "collecting", "Collect repair details before committing.")
    try:
        d = extract(s["input"], s.get("extracted_details"), s["customer_intent"])
    except ProviderFailure as e:
        return review(s, str(e))
    w = d.preferred_time
    s.update(
        extracted_details=d.model_dump(mode="json"),
        validation_errors=d.missing_fields,
        customer_intent=d.intent,
        urgency=d.urgency,
        preferred_time_slot=f"{w.start}-{w.end}" if w.start and w.end else None,
    )
    if d.do_not_call:
        s.update(do_not_call=True, call_status="opted_out")
        return respond(
            s, "We will not call again.", "opted_out", "Contact consent withdrawn.", "end"
        )
    if d.requires_human:
        return review(s, d.handoff_reason or "Extraction needs review.")
    if d.appliance and d.appliance != s["appliance"]:
        return review(s, "Reported appliance differs from the booking.")
    if d.intent == "cancel":
        s["clarifications"] += 1
        if s["clarifications"] > 2:
            return review(s, "Cancellation remains unclear.")
        # Destructive actions require explicit input at the calling node.
        return respond(
            s,
            "Please press 2 to cancel or 3 to reschedule.",
            "clarifying",
            "Cancellation needs explicit confirmation.",
        )
    if not d.missing_fields and d.intent in {"confirm", "reschedule"}:
        return dict(s, target="decision")
    s["clarifications"] += 1
    if s["clarifications"] > 3 or (w.is_ambiguous and s["clarifications"] >= 2):
        return review(s, "Repair details or preferred time remain unclear.")
    if d.intent == "unclear":
        return respond(
            s,
            "Will you cancel (2) or reschedule (3)?",
            "clarifying",
            "Customer is unavailable or gave conflicting instructions.",
        )
    if w.is_ambiguous:
        return respond(
            s,
            "Please give a specific start and end time for tomorrow.",
            "clarifying",
            "Ambiguous or invalid time range.",
        )
    labels = {
        "preferred_time": "start and end time",
        "problem": "appliance problem",
        "landmark": "nearby landmark",
    }
    ask = [labels[f] for f in d.missing_fields]
    if d.intent == "unknown":
        ask.append("confirmation (1) or reschedule (3)")
    return respond(
        s, "Please provide " + ", ".join(ask) + ".", "collecting", "Missing " + ", ".join(ask) + "."
    )
