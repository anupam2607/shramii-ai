from datetime import timedelta

import pytest

from app.core.config import SLOTS, tomorrow
from app.services.validation_service import extract


def test_other_date_cannot_claim_tomorrow():
    d = extract(
        f"Confirm, fridge not cooling, near SBI, {tomorrow() + timedelta(days=1)} {SLOTS[0]}"
    )
    assert d.preferred_time.is_ambiguous and "preferred_time" in d.missing_fields


@pytest.mark.parametrize(
    "text", ["2026-02-31 14:00-16:00", "today 09:00-11:00", "next week 09:00-11:00"]
)
def test_invalid_or_out_of_scope(text):
    assert extract(text).preferred_time.is_ambiguous


def test_explicit_tomorrow():
    d = extract(f"Confirm, fridge not cooling, near SBI, {tomorrow()} {SLOTS[0]}")
    assert d.preferred_time.date == tomorrow() and not d.missing_fields
