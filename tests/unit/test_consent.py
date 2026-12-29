import pytest

from app.services.validation_service import signals


@pytest.mark.parametrize(
    "reply",
    [
        "Please don’t cancel",
        "I don't want to cancel my appointment",
        "I do not want you to cancel",
        "I want to know how to cancel",
        "Maybe cancel",
        "रद्द मत करना",
        "cancel mat karo",
        "I do not want to reschedule",
    ],
)
def test_mention_is_not_consent(reply):
    assert signals(reply)[2] == "unclear"


def test_explicit_actions():
    assert signals("Please cancel and do not call again") == (True, False, "cancel")
    assert signals("Reschedule my fridge repair, it is not cooling")[2] == "reschedule"
    assert signals("I will not be home. Please cancel.")[2] == "cancel"
