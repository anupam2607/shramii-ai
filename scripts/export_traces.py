"""Capture real LangSmith SDK run trees on disk. This command never sends traces."""

import json
from importlib.metadata import version

from langgraph.types import Command
from langsmith import Client, tracing_context

from app.core.config import PROVIDER, ROOT
from app.services.llm_service import ProviderFailure
from scripts.traces import failure, success


class LocalCollector(Client):
    """LangChain emits separate client callbacks even in a local tracing context.

    Retain their identifiers for cross-checking against the finished SDK tree.
    No HTTP ingestion or credentials are needed.
    """

    def __init__(self):
        super().__init__(api_url="http://127.0.0.1:9", auto_batch_tracing=False)
        self.started = set()
        self.finished = set()

    def create_run(self, **run):
        self.started.add(str(run["id"]))

    def update_run(self, **run):
        self.finished.add(str(run["run_id"]))


# Include only the mock data needed for review. Omit runtime metadata, connection
# objects, exception stack paths and any configuration attached to the run.
FIELDS = {
    "visit",
    "visit_id",
    "kind",
    "input",
    "text",
    "number",
    "after",
    "customer_intent",
    "reply",
    "target",
    "stage",
    "route",
    "intent",
    "appliance",
    "problem",
    "landmark",
    "preferred_time",
    "language",
    "missing_fields",
    "urgency",
    "preferred_time_slot",
    "validation_errors",
    "call_status",
    "final_status",
    "appointment_status",
    "assigned_technician",
    "booking",
    "status",
    "reason",
    "decision_reason",
}


def selected(values):
    keep = {}
    for key, value in (values or {}).items():
        if key not in FIELDS:
            continue
        if isinstance(value, Command):
            value = {"resume": selected(value.resume)}
        elif isinstance(value, dict):
            value = {
                k: v
                for k, v in value.items()
                if k in FIELDS
                or k in {"start", "end", "date", "is_ambiguous", "technician_id", "slot"}
            }
        keep[key] = value
    return keep


def export(run):
    if not run.end_time:
        raise RuntimeError("Incomplete LangSmith run")
    return {
        "id": str(run.id),
        "trace_id": str(run.trace_id),
        "parent_run_id": str(run.parent_run_id) if run.parent_run_id else None,
        "name": run.name,
        "run_type": run.run_type,
        "start_time": run.start_time.isoformat(),
        "end_time": run.end_time.isoformat(),
        "inputs": selected(run.inputs),
        "outputs": selected(run.outputs),
        "error": run.error.splitlines()[0].split("Traceback (most recent call last)")[0]
        if run.error
        else None,
        "child_runs": [export(child) for child in run.child_runs],
    }


def flatten(run):
    yield run
    for child in run["child_runs"]:
        yield from flatten(child)


def capture():
    if PROVIDER != "offline":
        raise RuntimeError("Use LLM_PROVIDER=offline for this local-only demonstration.")
    roots = []
    client = LocalCollector()
    with tracing_context(enabled="local", client=client, parent=False):
        success(langsmith_extra={"on_end": roots.append})
        try:
            failure(langsmith_extra={"on_end": roots.append})
        except ProviderFailure:
            pass
    if len(roots) != 2 or roots[0].error or not roots[1].error:
        raise RuntimeError("Expected one successful and one failed SDK root")
    good, bad = map(export, roots)
    nodes = list(flatten(good)) + list(flatten(bad))
    if (
        not client.started
        or client.started != client.finished
        or not client.started.issubset({node["id"] for node in nodes})
    ):
        raise RuntimeError("Missing LangChain callback in the SDK hierarchy")
    if good["outputs"].get("final_status") != "confirmed":
        raise RuntimeError("No successful booking recorded")
    if sum(n["name"] == "timeout" and bool(n["error"]) for n in flatten(bad)) != 2:
        raise RuntimeError("The two controlled timeouts were not observed")
    return good, bad


if __name__ == "__main__":
    out = ROOT / "docs" / "traces"
    out.mkdir(parents=True, exist_ok=True)
    for name, root in zip(("success", "failure"), capture(), strict=True):
        payload = {
            "capture": "LangSmith SDK local RunTree export, selected fields only",
            "langsmith_version": version("langsmith"),
            "llm_provider": PROVIDER,
            "hosted": False,
            "root": root,
        }
        (out / f"{name}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )
        print(name, root["trace_id"], len(list(flatten(root))), "runs", root["error"])
