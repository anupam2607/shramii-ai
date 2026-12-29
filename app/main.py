"""Synchronous handlers run in FastAPI's worker pool."""

import json
import logging
import time
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from pymongo.errors import PyMongoError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.config import PROVIDER, SLOTS, tomorrow
from app.core.exceptions import Conflict, Missing
from app.database.mongodb import flush, mongo
from app.database.postgres import engine, one, rows, run
from app.schemas.extraction import Details, Strict
from app.services.calls import turn
from app.services.llm_service import ProviderFailure
from app.services.scheduling_service import fill_open, roster
from app.services.validation_service import extract
from scripts.run_demo import demo
from scripts.run_test_cases import results
from scripts.seed_database import seed

app = FastAPI(title="Shramii • Repair visits", version="1.0")
log = logging.getLogger("uvicorn.error")


class Start(Strict):
    visit_id: str = Field(pattern=r"^\d{8}-[VW]\d{2}$")
    event_id: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=100)


class Reply(Start):
    after: str = Field(min_length=1, max_length=100)


class Text(Strict):
    text: str = Field(min_length=1, max_length=1200)


class Message(Reply, Text):
    pass


class Resolution(Strict):
    action: Literal["keep", "continue", "cancel"]
    event_id: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=100)


class Outcome(BaseModel):
    model_config = {"extra": "allow"}
    visit_id: str
    thread_id: str
    event_id: str
    call_status: str
    final_status: str
    decision_reason: str
    reply: str
    route: list[str]
    conversation_history: list[dict]
    target: Literal["customer", "end", "human"]
    appointment_status: str
    requires_human: bool
    do_not_call: bool


@app.middleware("http")
async def request_log(request: Request, call_next):
    t = time.perf_counter()
    response = await call_next(request)
    log.info(
        json.dumps(
            {
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "elapsed_ms": round((time.perf_counter() - t) * 1000),
            }
        )
    )
    return response


@app.exception_handler(Conflict)
@app.exception_handler(Missing)
@app.exception_handler(ProviderFailure)
@app.exception_handler(SQLAlchemyError)
@app.exception_handler(PyMongoError)
async def errors(_, exc):
    if isinstance(exc, (Missing, Conflict, ProviderFailure)):
        code = 404 if isinstance(exc, Missing) else 409 if isinstance(exc, Conflict) else 502
        return JSONResponse({"detail": str(exc)}, status_code=code)
    log.error(json.dumps({"failure": type(exc).__name__}))
    if isinstance(exc, IntegrityError):
        return JSONResponse({"detail": "Write conflict. Refresh and retry."}, status_code=409)
    return JSONResponse(
        {"detail": "Database unavailable. Retry the same event ID."}, status_code=503
    )


def query(sql):
    with engine.connect() as db:
        return rows(db, sql, d=tomorrow())


@app.get("/health")
def health() -> dict:
    with engine.connect() as db:
        pending = run(db, "SELECT count(*) FROM events WHERE NOT delivered").scalar()
    mongo.command("ping")
    return {
        "provider": PROVIDER,
        "tomorrow": tomorrow(),
        "slots": SLOTS,
        "postgres": "ready",
        "mongo": "ready",
        "pending_documents": pending,
    }


@app.get("/customers")
def customers() -> list[dict]:
    return query("SELECT * FROM customers ORDER BY id")


@app.get("/visits")
def visits() -> list[dict]:
    return query("""SELECT v.*,c.name,c.do_not_call,s.slot,s.technician_id,
    (SELECT payload FROM events e WHERE e.visit_id=v.id ORDER BY e.created_at DESC LIMIT 1) AS latest
    FROM visits v JOIN customers c ON v.customer_id=c.id LEFT JOIN schedule s ON v.id=s.visit_id AND s.active
    WHERE v.day=:d ORDER BY v.id""")


@app.get("/technicians")
def technicians() -> list[dict]:
    return query("""SELECT t.*,array_agg(DISTINCT k.appliance) skills,array_agg(DISTINCT a.slot) slots
    FROM technicians t JOIN technician_skills k ON t.id=k.technician_id JOIN technician_availability a
    ON a.technician_id=t.id WHERE a.day=:d GROUP BY t.id ORDER BY t.id""")


@app.post("/calls/start")
def start(body: Start) -> Outcome:
    return Outcome.model_validate(turn(body.visit_id, key=body.event_id))


@app.post("/calls/no-answer")
def no_answer(body: Reply) -> Outcome:
    return Outcome.model_validate(
        turn(body.visit_id, "no_answer", key=body.event_id, after=body.after)
    )


@app.post("/calls/respond")
def respond(body: Message) -> Outcome:
    return Outcome.model_validate(
        turn(body.visit_id, "respond", body.text, body.event_id, body.after)
    )


@app.post("/details/extract")
def details(body: Text) -> Details:
    return extract(body.text)


@app.post("/faq/ask")
def faq(body: Message) -> Outcome:
    """Use an open call. An unanswered question creates a durable review."""
    question = body.text if body.text.endswith("?") else body.text + "?"
    return Outcome.model_validate(
        turn(body.visit_id, "respond", question, body.event_id, body.after)
    )


@app.get("/schedule/tomorrow")
def schedule() -> list[dict]:
    with engine.connect() as db:
        return roster(db)


@app.post("/schedule/generate")
def generate() -> dict:
    with engine.begin() as db:
        replacements = fill_open(db)
        return {"replacements": replacements, "schedule": roster(db)}


@app.get("/waiting-list")
def waiting() -> list[dict]:
    return query(
        "SELECT w.*,c.name,c.do_not_call FROM waiting_list w JOIN customers c ON w.customer_id=c.id WHERE day=:d ORDER BY rank"
    )


@app.get("/handoffs")
def reviews() -> list[dict]:
    return query("""SELECT h.*,v.appliance,c.name FROM human_handoffs h JOIN visits v ON h.visit_id=v.id
        JOIN customers c ON c.id=v.customer_id WHERE day=:d ORDER BY resolved_at NULLS FIRST, urgency DESC,h.created_at""")


@app.post("/handoffs/{id}/resolve")
def resolve(id: int, body: Resolution) -> Outcome:
    with engine.connect() as db:
        h = one(db, "SELECT visit_id FROM human_handoffs WHERE id=:i", i=id)
    if not h:
        raise Missing("Unknown review.")
    return Outcome.model_validate(
        turn(h["visit_id"], "resolve", body.action, key=body.event_id, handoff=id)
    )


@app.get("/logs")
def logs() -> list[dict]:
    return query("""SELECT e.created_at,e.visit_id,e.payload->'route' AS route,e.payload->>'final_status' AS status,
        r.kind,r.input,r.call_status,r.reason,r.retry_at,e.delivered
        FROM events e JOIN call_responses r USING(event_id) JOIN visits v ON v.id=e.visit_id
        WHERE v.day=:d ORDER BY e.created_at DESC""")


@app.post("/documents/flush")
def documents() -> dict:
    flush()
    return health()


@app.get("/evidence")
def evidence() -> dict:
    """Read-only demonstration of the actual local SQL schema and saved documents."""
    columns = query("""SELECT table_name,string_agg(column_name, ', ' ORDER BY ordinal_position) AS columns
        FROM information_schema.columns WHERE table_schema=current_schema() AND table_name IN
        ('customers','technicians','visits','schedule','waiting_list','call_responses','human_handoffs')
        GROUP BY table_name""")
    doc = mongo.agent_decisions.find_one(
        {"requires_human": True, "visit_id": {"$regex": f"^{tomorrow():%Y%m%d}"}},
        sort=[("created_at", -1)],
    )
    return {"tables": columns, "document": doc}


@app.post("/demo/seed")
def prepare_day() -> dict:
    """Create missing fixtures for tomorrow, preserving contact preferences and bookings."""
    seed()
    return {"day": tomorrow(), "reservations": len(schedule())}


@app.post("/demo/run")
def run_demo() -> dict:
    """Run ten fictional conversations on fresh fixtures. Subsequent calls replay receipts."""
    return demo()


@app.get("/demo/results")
def demo_results() -> list[dict]:
    return results()
