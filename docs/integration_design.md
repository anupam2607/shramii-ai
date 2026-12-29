# Connecting a booking platform

Proposed boundary for production. All calls in the submitted application are simulated.

~~~mermaid
flowchart LR
    B[Existing booking platform] --> A[Appointment API]
    A --> V[Voice provider]
    V --> W[Signed webhook handler]
    W --> G[LangGraph workflow]
    G --> P[(PostgreSQL)]
    P -->|outbox| M[(MongoDB)]
    G <-->|interrupt / resume| H[Human support dashboard]
    P --> U[Schedule update API]
    U --> B
~~~

**Intake.** GET /appointments?day=tomorrow returns a visit reference, a consent flag and a version. Use OAuth client credentials over TLS. Check suppression immediately before requesting a call.

**Events.** POST /voice/events receives DTMF, no-answer, transcript and ended events. Example request `{"id":"E4","visit":"V09","kind":"dtmf","key":"1"}` returns HTTP 202 with `{"accepted":"E4"}` after durable intake. Verify the provider signature against the raw request and timestamp, reject stale requests and deduplicate by provider event ID.

**State.** Keep visits, customers, schedule, technician skills, responses, waiters, handoffs and delivery events in PostgreSQL. Mirror transcripts, extraction and reasons into MongoDB by event ID. Roll back on conflict, re-read availability and request agreement before moving. Retry an unavailable document store from the outbox.

**Return path.** PATCH /appointments/V09 with `If-Match: 4`, an idempotency key and `{"status":"confirmed","slot":"16:00-18:00"}` returns HTTP 200 with `{"version":5}`. Reconcile 409/412 against the upstream version. Retry timeouts and 5xx with capped exponential backoff and jitter. Quarantine exhausted deliveries.

**Exceptions.** Retry a failed model once, then interrupt for support. Immediately escalate urgent or ungrounded cases. Show a human the original text and current reservation, capture a decision and resume the same thread. Correlate redacted logs by visit, event and trace. Alert on queue age, failed callbacks, delivery lag and repeated collisions.
