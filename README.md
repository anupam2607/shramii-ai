# Shramii AI
## Intelligent Repair Visit Orchestration System

A repair desk has ten visits booked for tomorrow, three technicians and four customers waiting. A locked home wastes a trip. This application confirms access, asks for repair details and keeps a recoverable schedule when customers change their minds, fail to answer or need support. **All people, addresses, numbers and prices are fictional.** The simulator places no calls.

[Scenario evidence](docs/test_results.md) · [Integration page](docs/integration_design.pdf) · [Database examples](docs/database_design.md) · [LangSmith SDK traces](docs/langsmith_traces.md) · [Training examples](data/training_examples.jsonl)

## Verification

All eight assignment scenarios passed against PostgreSQL, MongoDB and the multilingual FAISS index. The same suite ran on Windows and in Docker. Each run passed 61 tests and skipped the one live Groq test because no provider key was configured.

The [successful confirmation](docs/traces/success.json) and [controlled failure](docs/traces/failure.json) are local LangSmith SDK run trees. They include timestamps, parent IDs and selected fields from the mock interactions. No hosted trace URLs or cloud inference are claimed. The recorded walkthrough uses a 29 December 2026 service day. The trace exports use a separate 30 December fixture. Both use the same dynamic booking logic.

## Start with Docker Desktop on Windows

Run PowerShell in the directory containing this README. Use Linux containers. The initial image build downloads Python packages and CPU PyTorch. The first retrieval downloads roughly 470 MB of multilingual weights. Allow network access to Docker Hub, PyPI, the PyTorch CPU wheel index and Hugging Face. Later runs reuse the models volume.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
Invoke-RestMethod http://127.0.0.1:8000/health
~~~

The setup command creates an ignored .env with a random local PostgreSQL password only when the file is absent. It runs `docker compose up -d --build --wait`. The API entrypoint runs Alembic and the idempotent seed before Uvicorn. Existing database volumes retain their original password. Preserve .env while reusing those volumes.

Open the [dashboard](http://127.0.0.1:8501) or [Swagger UI](http://127.0.0.1:8000/docs). The dashboard can be opened in a normal browser. The nine sections include the simulator, extraction preview, schedule, waiting list, human review queue, evidence, logs and case results. In a fresh fixture, start with **Test Case Results → Run demo** before manually starting calls. It changes the fictional bookings. To try V09 and V10 manually, run only the first eight scenarios with `docker compose exec api python -m scripts.run_test_cases` on fresh fixtures.

~~~powershell
# Optional warm-up. This also prints real retrieval scores.
docker compose exec api python -m app.rag.retriever
# Run the same ten conversations from the terminal instead of the dashboard.
docker compose exec api python -m scripts.run_demo
docker compose exec api python -m pytest -q -rs
docker compose exec api python -m scripts.validate_dataset
docker compose exec api python -m pip check
~~~

For a new independent rehearsal, set APP_SCHEMA in .env to a new lowercase name such as rehearsal2 and run `docker compose up -d --force-recreate --wait api dashboard`. This also selects a fresh MongoDB database. Existing namespaces stay intact. Never change namespace to bypass a real user's contact refusal. Here the namespaces are isolated fictional datasets. Seeding a second time in one namespace does not reset decisions. For a new IST day select **Prepare tomorrow's mock visits** on an empty dashboard, rerun the seed command below or restart the API. For all eight scripted cases on a later day, use a fresh fictional namespace so V08 starts with no existing refusal. Restarting never resets permanent opt-outs.

~~~powershell
docker compose exec api python -m scripts.seed_database
docker compose ps
docker compose logs --tail 60 api
docker compose down
~~~

The last command is for shutdown. Named volumes remain. Host ports are 8000, 8501, 55432 and 57017 on loopback. MongoDB has no authentication in this isolated demo. Do not expose it or the API to a public network.

## Native Python 3.11 with containerized databases

Use this alternative for development. Install CPython 3.11 x64 with the Windows launcher. If you already used the full Compose option, stop the app containers before starting native services. Docker still supplies the databases. Avoid replacing an existing .env.

~~~powershell
if (!(Test-Path .env)) {
    $sample = [IO.File]::ReadAllText("$PWD\.env.example")
    [IO.File]::WriteAllText("$PWD\.env", $sample.Replace("POSTGRES_PASSWORD=", "POSTGRES_PASSWORD=" + [guid]::NewGuid().ToString("N")))
}
docker compose stop api dashboard
docker compose up -d --wait postgres mongo
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.seed_database
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

Open another PowerShell in the same folder.

~~~powershell
.\.venv\Scripts\python.exe -m streamlit run frontend/dashboard.py --server.address 127.0.0.1
~~~

If you use an activated Python 3.11 environment, substitute `python` for the explicit executable. A compatible local copy of E5 can be selected with EMBEDDING_MODEL in .env. Use the public model name in Docker, or mount a model directory and use its container path.

## Configuration

| Variable | Purpose |
|---|---|
| POSTGRES_PASSWORD | Generated local database password. The user and database are repair |
| PGHOST, PGPORT, MONGO_URI | Native defaults point to loopback. Compose overrides these with service names |
| APP_SCHEMA | Dedicated PostgreSQL schema and suffix of the MongoDB database |
| SLOTS | Four ordered, non-overlapping windows in 24-hour format. Use a new schema when changing them |
| RETRY_LIMIT, RETRY_MINUTES | Two retries after the first attempt, 15 minutes apart by default |
| LLM_PROVIDER | offline uses explicit rules. groq enables LangChain chat calls |
| LLM_MODEL, GROQ_API_KEY, LLM_TIMEOUT | Choose an available Groq model and private key. Timeout defaults to 12 seconds per attempt |
| EMBEDDING_MODEL, RAG_THRESHOLD | intfloat/multilingual-e5-small and 0.81. The local FAISS path is used in both modes |
| LANGSMITH_TRACING, LANGSMITH_API_KEY, LANGSMITH_PROJECT | Private tracing is opt-in. See [reproduction](docs/langsmith_traces.md) |
| API_URL | Streamlit backend. Defaults to the native loopback API. Compose sets it internally |

**No API key is needed for offline extraction.** Offline here means no hosted model or tracing after dependencies and public embeddings are cached. It still uses both real databases. To try Groq, supply the key, change LLM_PROVIDER to groq, choose a model entitled to use tools, and recreate the API. Missing provider credentials never produce simulated LLM responses.

## Architecture and responsibilities

![Graph execution and routing table](docs/agent_flow.svg)

The [raw Mermaid chart](docs/agent_flow.mmd) is exported from the compiled StateGraph. [Architecture](docs/architecture.md) and [workflow](docs/workflow.md) explain transaction and interrupt boundaries.

| Location | Responsibility |
|---|---|
| app/main.py | FastAPI endpoints, typed input and outcome models, structured request logs |
| app/agents | Calling handles DTMF, opt-out and safety. Detail asks follow-ups. Decision gates deterministic allocation |
| app/graph | Typed shared state, conditional edges, customer and operator interrupts, PostgreSQL checkpoint saver |
| app/services | One-turn transaction, validation, LangChain prompts and skill-aware scheduling |
| app/database, migrations | SQLAlchemy Core with psycopg, Alembic SQL, PyMongo indexes and retryable delivery |
| app/rag, data | Markdown handbook, multilingual sentence transformer, FAISS search, fixtures and training examples |
| frontend, scripts, tests | Streamlit API client, reproducible CLI runs and automated verification |

The customer hears “Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule.” Key 1 expresses intent. The appointment is only committed after details validate. Key 2 releases once. Key 3 seeks a compatible replacement. A missed call preserves capacity and records a due time. An operator controls retries in this simulation. Contact refusal disables future calls independently of the booking.

**Multilingual details.** The agent preserves input in English, Devanagari Hindi, Romanized Hindi and Hinglish. Try “Mera fridge cooling nahi kar raha hai, ghar SBI bank ke paas hai, kal subah 10 se 12 baje aa jana.” The preview keeps 10:00–12:00. It does not silently round it to a bookable slot. Pydantic validates the schema, explicit corrections replace older fields, and missing or conflicting values prompt clarification. Live mode uses ChatPromptTemplate and ChatGroq.with_structured_output. Danger and suppression checks precede hosted calls.

**Grounding.** Each Markdown heading forms one chunk with a title, example queries, body and stable source ID. Normalized [multilingual E5](https://huggingface.co/intfloat/multilingual-e5-small) passage and query embeddings use the required prefixes. FAISS IndexFlatIP retrieves three candidates. Filtering combines cosine similarity with topic evidence from the documents. A live model may select only a retrieved source. The application quotes its passage, preserving the price wording. Unknowns create a human interrupt. The visit fee is an illustrative INR 200 including inspection. Final parts and labour costs are unavailable. See [retrieval checks](docs/retrieval.md).

**Allocation.** Keep a valid existing assignment when possible. Filter by skill, day, exact customer-agreed interval and availability. Sort by time and technician ID. Offer compatible choices when full and recheck after agreement. A date-level transaction lock protects the short allocation step. Partial unique indexes on active (technician_id, day, slot) and active visit_id prevent races. The original slot remains committed until the transaction securing the replacement succeeds. Refill a released slot by ascending waiting rank, skill, prior exact-window acceptance and customer ID. An empty consent list means no booking. This is a deterministic greedy policy with no claim of global optimality.

**Persistence.** PostgreSQL owns constraints, reservations, visit state, idempotency receipts, checkpoints and pending work. MongoDB stores evolving message arrays, extracted JSON and decision evidence for flexible inspection. A PostgreSQL outbox tracks delivery to MongoDB by event ID. If MongoDB is down, a later turn or POST /documents/flush retries the upserts. [Schema, SQL output and failure model](docs/database_design.md) · [Actual document](docs/mongo_document.json).

~~~sql
SET search_path TO repair;
SELECT technician_id, slot, visit_id FROM schedule
WHERE active AND day=(now() AT TIME ZONE 'Asia/Kolkata')::date+1
ORDER BY technician_id, slot;
~~~

~~~javascript
db.agent_decisions.find({requires_human:true}, {visit_id:1, handoff_reason:1})
~~~

## API and replay

| Purpose | Methods |
|---|---|
| Inspect | GET /health, /customers, /visits, /technicians, /logs, /evidence |
| Conversation | POST /calls/start, /calls/respond, /calls/no-answer, /faq/ask |
| Standalone validation | POST /details/extract with a text field |
| Planning | GET /schedule/tomorrow, /waiting-list and POST /schedule/generate |
| Support | GET /handoffs and POST /handoffs/{id}/resolve with action keep, continue or cancel |
| Reproduction | POST /demo/seed, POST /demo/run, GET /demo/results and POST /documents/flush |

The following example starts a **fresh** V09. Send a new event_id for each new turn and reuse the exact body after a transport failure. The after field is the last accepted event_id. A changed replay or stale cursor receives HTTP 409. An unknown visit receives 404. Invalid input shapes receive 422. Human review uses an actual LangGraph interrupt and Command resume on the same thread.

~~~powershell
$api = "http://127.0.0.1:8000"
$v = Invoke-RestMethod "$api/visits" | Where-Object { $_.id -like "*-V09" }
$a = Invoke-RestMethod "$api/calls/start" -Method Post -ContentType application/json -Body (@{visit_id=$v.id;event_id=[guid]::NewGuid().ToString()} | ConvertTo-Json)
$b = Invoke-RestMethod "$api/calls/respond" -Method Post -ContentType application/json -Body (@{visit_id=$v.id;after=$a.event_id;text="1";event_id=[guid]::NewGuid().ToString()} | ConvertTo-Json)
Invoke-RestMethod "$api/calls/respond" -Method Post -ContentType application/json -Body (@{visit_id=$v.id;after=$b.event_id;text="Fridge not cooling, near Lotus Gate, 16:00-18:00";event_id=[guid]::NewGuid().ToString()} | ConvertTo-Json)
~~~

## Testing and evidence

These commands assume the native Python environment is active and the databases are running. The full suite uses a generated test schema and MongoDB database that it cleans up. Search tests use real weights. Provider error tests use injected failures. The live test skips without GROQ_API_KEY. The CLI demo uses the current interactive fixture, so reserve a fresh namespace for it.

~~~powershell
python -m pytest -q -rs
python -m pytest tests/unit -q
python -m pytest tests/integration tests/scenarios -q
python -m pytest tests/live -q -rs
python -m scripts.validate_dataset
python -m scripts.run_test_cases
python -m scripts.run_demo
python -m scripts.evidence
python -m scripts.export_graph
python -m scripts.traces
python -m scripts.export_traces
~~~

To run any of these commands in Docker prefix it with `docker compose exec api`. A script writes generated reports into its own filesystem. Copy regenerated evidence back with `docker compose cp api:/srv/docs/. ./docs/` if desired. Case results are stored by day. Re-running the demo replays its receipts. To perform a new experiment, choose another APP_SCHEMA.

| Case | Simulator input | Observe |
|---|---|---|
| V01 | 7 | Invalid attempt, bounded retry |
| V02 | No answer | Retry timestamp and intact slot |
| V03 | 1 then “Actually, I will not be home.” | Cancel or move clarification |
| V04 | 1 then “Come sometime after lunch, maybe.” and “Maybe after lunch.” | Precision requested, then human |
| V05 | 3 then “Water purifier leaking, near Lotus Gate, 09:00-11:00” | Full window, alternative with old slot held |
| V06 | 1 then “There is a burning smell from the appliance.” | Urgent review before allocation |
| V07 | “How much will the repair cost?” | Pricing evidence, unknown final quote, review |
| V08 | “Do not call me again.” | Suppression without cancellation |

## Limits and next steps

The offline vocabulary is finite. A free-form answer can require rephrasing. Retrieval thresholds are calibrated on a small synthetic sample. Four configured windows, one daily visit per customer, one service area and fixed availability keep dispatch explainable. The simulator allows manual retry attempts and operator clearance. Production would require provider authentication, independent retry workers, retention controls, permissioned access, language evaluation and travel-time planning. Real telephony, model training and the booking platform remain outside this submission. The [one-page integration design](docs/integration_design.pdf) covers the proposed interfaces.
