import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
os.environ.setdefault("OMP_NUM_THREADS", "3")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
IST = ZoneInfo("Asia/Kolkata")
SCHEMA = os.getenv("APP_SCHEMA", "repair")
if not re.fullmatch("[a-z][a-z0-9_]{0,38}", SCHEMA):
    raise ValueError("Invalid APP_SCHEMA")
SLOTS = os.getenv("SLOTS", "09:00-11:00,11:00-13:00,14:00-16:00,16:00-18:00").split(",")
last = "00:00"
for slot in SLOTS:
    a, b = slot.split("-")
    if (
        not all(datetime.strptime(t, "%H:%M").strftime("%H:%M") == t for t in (a, b))
        or not last <= a < b
    ):
        raise ValueError("Use ordered non-overlapping HH:MM-HH:MM slots")
    last = b
if len(SLOTS) != 4:
    raise ValueError("The demo fixture requires four slots")
LIMIT = max(1, min(int(os.getenv("RETRY_LIMIT", "2")), 5))
MINUTES = max(1, int(os.getenv("RETRY_MINUTES", "15")))
PROVIDER = os.getenv("LLM_PROVIDER", "offline")
if PROVIDER not in {"offline", "groq"}:
    raise ValueError("Choose offline or groq")


def tomorrow():
    return datetime.now(IST).date() + timedelta(days=1)


def vid(n):
    return f"{tomorrow():%Y%m%d}-V{n:02}"
