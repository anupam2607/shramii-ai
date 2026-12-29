from unittest.mock import Mock

import pytest

from app.agents.calling_agent import calling
from app.schemas.extraction import Details
from app.services.llm_service import ProviderFailure, invoke
from app.services.validation_service import extract, signals
from scripts.validate_dataset import validate


def test_hindi():
    d = extract("मेरा फ्रिज ठंडा नहीं हो रहा, घर मंदिर के पास है, कल 9 से 11 बजे।")
    assert (d.language, d.problem, d.landmark, d.preferred_time.start) == (
        "hi",
        "Not cooling",
        "Near मंदिर",
        "09:00",
    )


def test_romanized():
    d = extract(
        "Mera fridge cooling nahi kar raha hai, ghar SBI bank ke paas hai, kal subah 10 se 12 baje aa jana."
    )
    assert (
        d.preferred_time.end == "12:00"
        and d.language == "hi-Latn"
        and d.landmark == "Near SBI bank"
    )


def test_merge_correction():
    a = extract("Mera fridge not cooling hai, near Lotus Gate")
    assert a.language == "hinglish" and a.missing_fields == ["preferred_time"]
    b = extract("Actually near SBI Bank, 14:00-16:00", a.model_dump())
    assert b.landmark == "near SBI Bank" and b.problem == "Not cooling" and not b.missing_fields


@pytest.mark.parametrize(
    "t", ["19:00-10:00", "24:00-26:00", "14:90-16:00", "maybe at lunch", "9 to 11 or 2 to 4"]
)
def test_ambiguous(t):
    assert extract(t).preferred_time.is_ambiguous


def test_unsupported_and_changes():
    assert extract("my television is broken").requires_human
    assert signals("cancel and reschedule")[2] == "unclear"
    assert signals("do not cancel")[2] != "cancel"
    assert signals("कॉल मत करना")[0]
    assert extract("जलने की गंध आ रही है").urgency == "urgent"


@pytest.mark.parametrize("bad", [TimeoutError(), {"intent": "fabricated"}, None])
def test_bad_model(bad):
    model = Mock()
    if isinstance(bad, Exception):
        model.invoke.side_effect = bad
    else:
        model.invoke.return_value = bad
    with pytest.raises(ProviderFailure):
        invoke(model, "test", Details)
    assert model.invoke.call_count == 2


def test_training():
    assert validate() == 10


def test_bound():
    s = {"input": "7", "kind": "respond", "retry_count": 0}
    from app.core.config import LIMIT

    for _ in range(LIMIT + 1):
        s = calling(s)
    assert s["requires_human"]
