import os

import pytest


@pytest.mark.skipif(not os.getenv("GROQ_API_KEY"), reason="No Groq credential")
def test_hosted(monkeypatch):
    from app.services import llm_service

    monkeypatch.setattr(llm_service, "PROVIDER", "groq")
    d = llm_service.model_details("Confirm. My fridge is not cooling, near Gate 4, 09:00 to 11:00.")
    assert (
        d.appliance == "refrigerator"
        and d.problem
        and d.landmark
        and d.preferred_time.start == "09:00"
    )
