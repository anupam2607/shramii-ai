"""Two private runs. No public sharing or trace-link generation."""

import os
from uuid import uuid4

from langchain_core.runnables import RunnableLambda
from langsmith import traceable, tracing_context

from app.core.config import SLOTS
from app.schemas.extraction import Details
from app.services.llm_service import ProviderFailure, invoke
from scripts.run_test_cases import simulate


@traceable(name="Shramii • confirmation")
def success():
    state = simulate(
        9, ["1", f"Fridge not cooling, near Lotus Gate, {SLOTS[3]}"], "trace-" + uuid4().hex
    )
    if state[-1]["final_status"] != "confirmed":
        raise RuntimeError("Confirmation did not complete")
    return state[-1]


def timeout(_):
    raise TimeoutError("Controlled provider timeout for trace demonstration")


@traceable(name="Shramii • provider failure after retries")
def failure():
    return invoke(RunnableLambda(timeout), "Fridge not cooling", Details)


def main():
    enabled = os.getenv("LANGSMITH_TRACING", "false").lower() == "true"
    if enabled and not os.getenv("LANGSMITH_API_KEY"):
        raise SystemExit("Set LANGSMITH_API_KEY first")
    print("Private tracing enabled" if enabled else "Local rehearsal only. No hosted traces.")
    with tracing_context(enabled=enabled):
        print(success()["reply"])
        try:
            failure()
        except ProviderFailure as exc:
            # Catch outside the trace, so the root actually fails.
            print(exc, "No booking mutation was attempted.")
        else:
            raise RuntimeError("Expected a failed run")
    if enabled:
        from langchain_core.tracers.langchain import wait_for_all_tracers

        wait_for_all_tracers()


if __name__ == "__main__":
    main()
