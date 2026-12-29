from typing import TypedDict


class State(TypedDict, total=False):
    thread_id: str
    customer_id: str
    visit_id: str
    appliance: str
    original_booking: dict | None
    call_status: str
    dtmf_input: str | None
    conversation_history: list[dict]
    customer_intent: str
    extracted_details: dict
    preferred_time_slot: str | None
    urgency: str
    validation_errors: list[str]
    requires_human: bool
    handoff_reason: str | None
    do_not_call: bool
    retry_count: int
    clarifications: int
    assigned_technician: str | None
    final_status: str
    decision_reason: str
    kind: str
    input: str | None
    route: list[str]
    target: str
    reply: str
    faq: dict | None
    resolution: str | None
    alternatives: list[str]
    replacement: dict | None
    stage: str
    handoff_id: int | None


def respond(s, message, status, reason, target="customer", **kwargs):
    return {
        **s,
        "reply": message,
        "decision_reason": reason,
        "final_status": status,
        "target": target,
        **kwargs,
    }


def review(s, reason, message=None):
    return respond(
        s,
        message or reason + " A specialist will review your case.",
        "human_review",
        reason,
        "human",
        requires_human=True,
        handoff_reason=reason,
    )
