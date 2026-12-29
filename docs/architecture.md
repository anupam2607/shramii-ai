# Repair visit architecture

The text simulator models a phone conversation. Only fixture identifiers such as MOCK-C09 are used. The application never dials, records a microphone or sends a booking to a third party.

~~~mermaid
flowchart LR
    UI[Streamlit] --> HTTP[FastAPI]
    HTTP --> T[One turn]
    CLI[Demo and case runner] --> T
    T --> G[StateGraph]
    G --> L[Details schema and validation]
    L -->|optional| M[LangChain with ChatGroq]
    G --> R[E5 and FAISS]
    R --> K[Local FAQ and pricing]
    G --> D[Decision and allocation]
    T --> P[(PostgreSQL)]
    D --> P
    G <-->|checkpoints| P
    P -->|outbox| N[(MongoDB)]
    G -. opt in .-> S[Private LangSmith project]
~~~

## Inspect a single call

1. Find the visit in GET /visits. A date-prefixed visit ID is also the checkpoint thread. The latest accepted event is the cursor for the next reply.
2. In app/services/calls.py, follow the customer and visit row locks, the replay receipt, the graph invocation and the final write. Transactions only span one input. No connection stays checked out while someone types.
3. Compare the customer message with the structured fields. Offline extraction uses an explicit vocabulary and patterns. Groq mode asks for Pydantic fields and replaces high-risk guesses with deterministic checks. A recognized numeric window is required for allocation.
4. Inspect the graph route. Scheduling is a deterministic service. An urgent report pauses before allocation. A resolved FAQ returns to the existing input stage.
5. Inspect the active schedule and its one-line reason, then use the event ID in MongoDB. A replay of a committed event returns its receipt, even if another input has arrived since.

## Boundaries

The design trades throughput for a short critical section and a straightforward explanation. Individual requests use synchronous SQLAlchemy connections in worker threads. Retrieving or calling a model still holds that visit lock. Concurrent reservations are serialized per day, with independent PostgreSQL uniqueness constraints. The first model download is the most expensive path. Provision the embedding cache before the review.

A production rollout would add authenticated operator roles, encrypted connections, a scheduler for due retries and outbox delivery, a consent service, retention controls and load testing. [Proposed integration](integration_design.pdf) describes this boundary.
