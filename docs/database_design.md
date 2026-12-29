# Data model and evidence

The exact keys, constraints and indexes are in [the initial migration](../migrations/versions/001.sql). The migration establishes a separate schema per workspace. The seed step creates LangGraph's own checkpoint tables with PostgresSaver.setup() before loading fixtures.

| Table | Owner and invariant |
|---|---|
| customers | Fictional address, unique mock phone and durable suppression shared across dates |
| technicians, technician_skills | Unique technician and appliance pairs |
| slot_config | Ordered windows. A GiST exclusion on time ranges prevents overlapping canonical slots |
| technician_availability | One qualified time position per technician, day and slot |
| visits | One appliance request per customer per day and the current appointment status |
| schedule | Assignment history. Only active rows occupy a slot. Skill, availability and visit appliance are foreign keys |
| waiting_list | Daily rank, accepted windows and at most one linked replacement |
| call_responses | One inbound event or simulated attempt per event ID. Includes invalid keys and unanswered retries |
| human_handoffs | One unresolved ticket per visit with original urgency and operator resolution |
| events | Request receipt and JSON outbox. The payload includes a copy of the conversation state |
| results | Immutable numbered snapshots per day for the scenario dashboard |

The application runs PostgreSQL READ COMMITTED. It locks the relevant customer and visit before testing the latest cursor. An advisory transaction lock by service day serializes allocation and refill. The final barriers are two partial unique indexes. Even a writer bypassing advisory locks cannot insert a second active assignment for the same visit or technician window. The contention test starts two independent transactions at a barrier and bypasses the application lock to exercise the database constraint.

A move selects an agreed free position under that lock and retires the old row inside the transaction before inserting the new one. Other transactions see the old booking until commit. If the insert fails, rollback restores the original. This also makes a released slot and its accepted FIFO replacement atomic. Review and clarification reservations remain held for capacity planning. Dispatchers must check visit status before dispatch.

## PostgreSQL demonstration

For a default installation, enter `docker compose exec postgres psql -U repair -d repair`. Use the active APP_SCHEMA if you changed it.

~~~sql
SET search_path TO repair;
\dt
\d schedule
SELECT s.technician_id, s.slot, s.visit_id, v.status
FROM schedule s JOIN visits v ON v.id=s.visit_id
WHERE s.active AND s.day=(now() AT TIME ZONE 'Asia/Kolkata')::date + 1
ORDER BY s.technician_id, s.slot;
~~~

Excerpt of the recorded run after the operator retained V06. See [the complete ordered result](schedule.csv) and [full SQL](schedule.sql).

~~~text
T01  09:00-11:00  20261229-V01  booked
T01  11:00-13:00  20261229-V04  review
T01  14:00-16:00  20261229-V07  review
T01  16:00-18:00  20261229-V09  confirmed
T02  09:00-11:00  20261229-V02  booked
T02  11:00-13:00  20261229-V05  clarifying
T02  14:00-16:00  20261229-V08  booked
T03  09:00-11:00  20261229-V03  clarifying
T03  11:00-13:00  20261229-V06  booked
T03  14:00-16:00  20261229-W02  replacement
~~~

## MongoDB demonstration

Enter `docker compose exec mongo mongosh shramii_repair`. This database name uses the configured schema as its suffix.

~~~javascript
db.agent_decisions.find({requires_human:true},
  {visit_id:1,thread_id:1,urgency:1,handoff_reason:1}).sort({created_at:-1})
db.call_transcripts.findOne({customer_id:"C09"}, {}, {sort:{created_at:-1}})
db.extracted_details.find({customer_id:"C09"}).sort({created_at:-1}).limit(1)
db.agent_decisions.getIndexes()
~~~

The query finds historical escalations, including ones that were later resolved. GET /handoffs reads the current SQL queue. [The saved document](mongo_document.json) was read from the recorded demo using PyMongo and exported as Extended JSON. All three collections use the SQL event ID as _id, indexes on thread_id and (visit_id, created_at), plus an escalation and urgency index on decisions. MongoDB accommodates variable-length transcripts, multilingual strings, evolving extraction schemas and retrieval evidence without widening a booking table. SQL has the constraints and transactions required to arbitrate competing assignments.

SQL commits first. A post-commit flush locks up to 100 pending receipts using SKIP LOCKED and upserts all three documents before marking each delivered. On a MongoDB error the row stays pending. Later turns, POST /documents/flush or `python -m app.database.mongodb` retry delivery. This is at-least-once delivery with idempotent keys. It is not a distributed transaction. A production worker would drain independently and redact or expire copied transcripts.

## Reproduction

Run `python -m scripts.evidence` after the demo to export live data for the current date. The dated files in this package are evidence snapshots. A fresh run uses tomorrow in Asia/Kolkata.
