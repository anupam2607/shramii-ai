from datetime import date as Date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Clock = r"^(?:[01]\d|2[0-3]):[0-5]\d$"


class Window(Strict):
    date: Date | None = None
    start: str | None = Field(default=None, pattern=Clock)
    end: str | None = Field(default=None, pattern=Clock)
    is_ambiguous: bool = False


class Details(Strict):
    intent: Literal["confirm", "reschedule", "cancel", "unclear", "unknown", "opt_out"] = "unknown"
    appliance: str | None = None
    problem: str | None = None
    landmark: str | None = None
    preferred_time: Window = Field(default_factory=Window)
    language: Literal["en", "hi", "hi-Latn", "hinglish"] = "en"
    urgency: Literal["normal", "urgent"] = "normal"
    safety_flags: list[str] = []
    missing_fields: list[str] = []
    requires_human: bool = False
    handoff_reason: str | None = None
    do_not_call: bool = False


class EvidenceChoice(Strict):
    source: str | None
