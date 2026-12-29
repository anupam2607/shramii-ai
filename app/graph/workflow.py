from functools import partial

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents.calling_agent import calling
from app.agents.decision_agent import decision, schedule
from app.agents.detail_agent import detail
from app.graph.state import State, respond, review
from app.rag.retriever import answer
from app.services.llm_service import ProviderFailure


def faq(s):
    try:
        a = answer(s["input"])
    except (ProviderFailure, OSError, RuntimeError) as e:
        return review(s, f"Knowledge lookup failed ({type(e).__name__}).")
    s["faq"] = a
    if a["fallback"]:
        return review(s, "FAQ does not resolve the question.", a["answer"])
    return respond(
        s, a["answer"] + " Please continue.", "answered", "Grounded in " + a["sources"][0]
    )


def receive(s, human=False):
    # interrupt re-executes this node. No write or external action precedes it.
    event = interrupt({"role": "human" if human else "customer", "message": s["reply"]})
    message = event.get("input") or "[no answer]"
    history = s["conversation_history"] + [
        {"role": "support" if event["kind"] == "resolve" else "customer", "text": message}
    ]
    s.update(
        **event,
        route=["human" if human else "customer"],
        conversation_history=history,
        faq=None,
        dtmf_input=None,
    )
    if not human or event["kind"] != "resolve":
        return dict(s, target="calling")
    s.update(
        requires_human=False,
        resolution=message,
        urgency="normal",
        handoff_reason=None,
        call_status="reviewed",
    )
    if message != "cancel":
        s["conversation_history"].append(
            {
                "role": "agent",
                "text": "Review completed. Please continue with your repair details."
                if message == "continue"
                else "Support retained the appointment.",
            }
        )
    if message == "cancel":
        return dict(s, customer_intent="cancel", target="decision")
    if message == "continue":
        return respond(
            s,
            "Review completed. Please continue with your repair details.",
            "collecting",
            "Support authorized further clarification.",
            stage="details",
            clarifications=0,
            retry_count=0,
        )
    return respond(
        s,
        "Support retained the appointment.",
        "reviewed",
        "Support reviewed and retained the booking.",
        "end",
    )


def stage(name, fn, s):
    out = fn(s)
    out["route"] = [*s["route"], name]
    if out["target"] in {"human", "end", "customer"}:
        out["conversation_history"] = s["conversation_history"] + [
            {"role": "agent", "text": out["reply"]}
        ]
    return out


def build(db=None):
    g = StateGraph(State)
    endpoints = {"customer": "customer", "human": "human", "end": END}
    nodes = {
        "calling": (
            calling,
            {**endpoints, "detail": "detail", "faq": "faq", "decision": "decision"},
        ),
        "detail": (detail, {**endpoints, "decision": "decision"}),
        "decision": (partial(decision, db), {"schedule": "schedule", "human": "human", "end": END}),
        "schedule": (partial(schedule, db), endpoints),
        "faq": (faq, {"human": "human", "customer": "customer"}),
    }
    g.add_edge(START, "calling")
    for name, (fn, targets) in nodes.items():
        g.add_node(name, partial(stage, name, fn))
        g.add_conditional_edges(name, lambda s: s["target"], targets)
    g.add_node("customer", receive)
    g.add_edge("customer", "calling")
    g.add_node("human", partial(receive, human=True))
    g.add_conditional_edges(
        "human",
        lambda s: s["target"],
        {"decision": "decision", "calling": "calling", "end": END, "customer": "customer"},
    )
    saver = PostgresSaver(db.connection.driver_connection) if db is not None else None
    return g.compile(checkpointer=saver, name="Repair visit")
