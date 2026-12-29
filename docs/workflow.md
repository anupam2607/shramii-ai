# LangGraph execution

![Compiled workflow](agent_flow.svg)

The [Mermaid export](agent_flow.mmd) comes from build().get_graph().draw_mermaid(). The SVG includes a validated confirmation walk followed by every outgoing adjacency. Run `python -m scripts.export_graph` to regenerate both from the current graph. Neither export sends graph data to a rendering server.

| From | Condition | Next step |
|---|---|---|
| Start | Seeded tomorrow visit, consent present | Calling agent emits the exact prompt |
| Customer interrupt | Reply or unanswered attempt | Calling agent checks stop, danger and keys |
| Calling | 1 or 3 | Detail prompt, then customer interrupt |
| Calling | 2 or explicit cancellation | Decision, release and eligible refill |
| Calling | Invalid or no answer | Retry on same thread, then review at the limit |
| Calling | Question | FAQ, evidence or review |
| Detail | Incomplete or vague | Ask only for unresolved fields, then escalate if still unclear |
| Detail | Valid | Decision and schedule |
| Schedule | Conflict | Offer compatible windows or review. No forced move |
| Human interrupt | Operator keeps booking | Close the review and retain the reservation |
| Human interrupt | Operator requests clarification | Return to customer input |
| Human interrupt | Operator records authorized cancellation | Decision and schedule |
| Either interrupt | Stop request | Persist suppression. Release only with explicit cancellation |

## Replay contract

Use a distinct event_id for each new action. Retry a transport failure with exactly the same event_id and request. Pass the last returned event_id as after on a new response. A duplicate receipt is harmless. A stale different reply receives 409. An opt-out bypasses a stale cursor so a delayed refusal is still honored. A new call on a suppressed customer receives 409.

The customer and human nodes call interrupt before any external effect. A suspended run ends the HTTP transaction. Command(resume=...) supplies the reply on the next request. SQL writes, handoffs, the event receipt and the PostgresSaver checkpoint use a shared psycopg connection with synchronous durability. A rollback test injects failure after allocation and then resumes the same earlier interrupt.

Retry policy defaults to two further attempts after the initial attempt. No-answer rows carry retry_at. The simulation lets an operator represent the next attempt immediately. It does not run a timer or auto-dial. No answer never cancels the reservation. The recursion limit is 12 per invocation. A person can continue a conversation across many bounded turns.
