import re

from app.core.config import LIMIT, MINUTES
from app.graph.state import respond, review
from app.services.validation_service import extract, signals

GREETING = "Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule."
ASK = "Please share the appliance problem, a nearby landmark and your preferred start and end time."


def calling(s):
    if s["kind"] == "start":
        return respond(
            s, GREETING, "awaiting_key", "Simulation opened.", call_status="ringing", stage="key"
        )
    t = (s["input"] or "").strip()
    s.update(call_status="answered", validation_errors=[], dtmf_input=t if t.isdigit() else None)
    opt, urgent, intent = signals(t)
    if opt:
        s.update(
            do_not_call=True,
            call_status="opted_out",
            customer_intent="cancel" if intent == "cancel" else "opt_out",
        )
        if intent == "cancel":
            return dict(s, target="decision", requires_human=False, urgency="normal")
        return respond(
            s,
            "We will not call again. Your appointment is unchanged.",
            "opted_out",
            "Customer withdrew calling consent.",
            "end",
        )
    if urgent:
        s.update(urgency="urgent", extracted_details=extract(t).model_dump(mode="json"))
        return review(s, "Urgent appliance report. Immediate human review required.")
    if s["kind"] == "no_answer" or (t.isdigit() and t not in ("1", "2", "3")):
        silent = s["kind"] == "no_answer"
        s["retry_count"] += 1
        s["call_status"] = "no_answer" if silent else "invalid"
        if s["retry_count"] > LIMIT:
            return review(s, "Retry limit reached. Booking held.")
        if silent:
            return respond(
                s,
                f"No answer. Retry in {MINUTES} minutes.",
                "retry_pending",
                "No response. Original booking held.",
            )
        return respond(s, "Invalid key. " + GREETING, "invalid", "Invalid DTMF key recorded.")
    if (
        "?" in t
        or "？" in t
        or re.search(r"^(how|what|when|which|can i|do you|is there|कितना|क्या|कब)\b", t.lower())
    ) and (intent != "unclear" or re.search(r"^(?:how|what|can i|could i)\b", t.lower())):
        return dict(s, target="faq")
    if t == "2" or intent == "cancel":
        return dict(s, target="decision", customer_intent="cancel")
    if t in ("1", "3"):
        s["customer_intent"] = "confirm" if t == "1" else "reschedule"
        if t == "3":
            s["preferred_time_slot"] = None
            s["extracted_details"] = {
                **s["extracted_details"],
                "preferred_time": {},
                "intent": "reschedule",
            }
        return dict(s, target="detail", stage="details")
    if (
        s["stage"] == "key"
        and intent == "unknown"
        and not re.search(
            "lunch|maybe|कल|time|subah|fridge|ac |purifier|microwave|फ्रिज|washing machine|leaking",
            t.lower(),
        )
    ):
        s.update(retry_count=s["retry_count"] + 1, call_status="invalid")
        if s["retry_count"] > LIMIT:
            return review(s, "Unrecognized response limit reached.")
        return respond(s, "I didn't understand. " + GREETING, "invalid", "Unrecognized response.")
    return dict(s, target="detail", stage="details")
