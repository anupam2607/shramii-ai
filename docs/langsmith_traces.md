# LangSmith run evidence

## Local SDK traces

[Successful confirmation](traces/success.json) · [Controlled failure](traces/failure.json)

These captures use LangSmith's local tracing context and the SDK's completed RunTree objects. They include original run IDs, parent IDs, timestamps, selected mock inputs, results and error summaries. The local collector keeps only LangChain callback identifiers to cross-check the hierarchy. No trace was uploaded. No hosted URL is claimed.

Run `docker compose exec api python -m scripts.export_traces` in offline mode on a seeded fixture with V09 available. Inspect `/srv/docs/traces` in the container or copy the results with `docker compose cp api:/srv/docs/traces ./local-traces`. From native Python, `python -m scripts.export_traces` writes into docs/traces. Each invocation uses fresh run IDs.

The success tree contains three customer turns. Two child nodes raise GraphInterrupt to wait for user input. These pauses are expected. The root completes with a confirmed booking. The failure tree records two real TimeoutError exceptions raised by a controlled provider stub followed by an uncaught ProviderFailure at the trace boundary. The caller handles it after recording the failed root.

## Optional hosted reproduction

Hosted links require an authorized private project and an API key. A business escalation in case seven is a successful workflow outcome and must not be passed off as a failed execution.

1. Work only with the fictional fixtures. Create a private LangSmith project, supply its API key locally and set the following in the ignored .env file. Enable tracing only when authorized to send the mock run data to that account.
2. Keep LLM_PROVIDER=offline for the deterministic rehearsal or set LLM_PROVIDER=groq and GROQ_API_KEY to include hosted extraction. Choose a currently entitled model in LLM_MODEL.
3. Use a seeded workspace where V09 is free of pending interrupts. Inside the repository run the commands below. The container command reloads .env through Compose. A running container will otherwise retain its earlier environment.

~~~dotenv
LANGSMITH_TRACING=true
LANGSMITH_PROJECT=shramii-repairs
LANGSMITH_API_KEY=replace-locally
~~~

~~~powershell
docker compose run --rm --no-deps api python -m scripts.traces
# Native Python alternative
python -m scripts.traces
~~~

Open the project in LangSmith and inspect each root.

| Run | Verification | Private link |
|---|---|---|
| Shramii • confirmation | Three turns for V09. Inspect the prompt, structured extraction, decision, schedule and final confirmed visit | Pending |
| Shramii • provider failure after retries | RunnableLambda raises a controlled TimeoutError. Both attempts fail and the root exits with ProviderFailure. No booking write is attempted | Pending |

The outer script catches the failure only after the traced root exits, so the process can report safe recovery. Graph nodes are traced via LangGraph. Decorators add extraction, retrieval, validation, individual provider attempts and allocation spans. The call event stores the root trace ID when tracing is active. Check your account’s run details, record the two verified private URLs and share only with an authorized reviewer. The script does not publish runs or manufacture URLs. Set tracing back to false after capture.

References for the implementation include the [interrupt API](https://docs.langchain.com/oss/python/langgraph/interrupts), [Groq integration](https://docs.langchain.com/oss/python/integrations/chat/groq) and [LangSmith graph tracing](https://docs.langchain.com/langsmith/trace-with-langgraph).
