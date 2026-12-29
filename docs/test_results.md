# Assignment scenarios
Run for 2026-12-29 IST using offline extraction, real PostgreSQL, MongoDB, LangGraph and E5/FAISS. Repeated boundary nodes show where a turn paused and resumed.

| Case | Last state | Result |
|---|---|---|
| 1 | invalid | PASS |
| 2 | retry_pending | PASS |
| 3 | clarifying | PASS |
| 4 | human_review | PASS |
| 5 | alternatives | PASS |
| 6 | human_review | PASS |
| 7 | human_review | PASS |
| 8 | opted_out | PASS |

## Case 1 · 20261229-V01

- **Inputs**  ['7']
- **Initial**  {'slot': '09:00-11:00', 'status': 'booked', 'appliance': 'refrigerator', 'technician_id': 'T01'}
- **Expected**  Record invalid key and allow retry.
- **Actual**  Invalid key. Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule.
- **Route**  calling → customer | customer → calling → customer
- **Database**  2 responses, 2 Mongo decisions, visit booked, review none, suppressed False, retry None, assignment {'technician_id': 'T01', 'slot': '09:00-11:00'}
- **Reason**  Invalid DTMF key recorded.
- **Status**  invalid
- **Passed**  True

## Case 2 · 20261229-V02

- **Inputs**  [None]
- **Initial**  {'slot': '09:00-11:00', 'status': 'booked', 'appliance': 'washing machine', 'technician_id': 'T02'}
- **Expected**  Queue a retry without changing the visit.
- **Actual**  No answer. Retry in 15 minutes.
- **Route**  calling → customer | customer → calling → customer
- **Database**  2 responses, 2 Mongo decisions, visit booked, review none, suppressed False, retry 2026-12-28 18:32:46.503735+00:00, assignment {'technician_id': 'T02', 'slot': '09:00-11:00'}
- **Reason**  No response. Original booking held.
- **Status**  retry_pending
- **Passed**  True

## Case 3 · 20261229-V03

- **Inputs**  ['1', 'Actually, I will not be home.']
- **Initial**  {'slot': '09:00-11:00', 'status': 'booked', 'appliance': 'air conditioner', 'technician_id': 'T03'}
- **Expected**  Withdraw intent and ask cancel or reschedule.
- **Actual**  Thanks for confirming. Please share the appliance problem, a nearby landmark and your preferred start and end time. / Will you cancel (2) or reschedule (3)?
- **Route**  calling → customer | customer → calling → detail → customer | customer → calling → detail → customer
- **Database**  3 responses, 3 Mongo decisions, visit clarifying, review none, suppressed False, retry None, assignment {'technician_id': 'T03', 'slot': '09:00-11:00'}
- **Reason**  Customer is unavailable or gave conflicting instructions.
- **Status**  clarifying
- **Passed**  True

## Case 4 · 20261229-V04

- **Inputs**  ['1', 'Come sometime after lunch, maybe.', 'Maybe after lunch.']
- **Initial**  {'slot': '11:00-13:00', 'status': 'booked', 'appliance': 'microwave', 'technician_id': 'T01'}
- **Expected**  Ask for a precise window then escalate.
- **Actual**  Thanks for confirming. Please share the appliance problem, a nearby landmark and your preferred start and end time. / Please give a specific start and end time for tomorrow. / Repair details or preferred time remain unclear. A specialist will review your case.
- **Route**  calling → customer | customer → calling → detail → customer | customer → calling → detail → customer | customer → calling → detail → human
- **Database**  4 responses, 4 Mongo decisions, visit review, review 1, suppressed False, retry None, assignment {'technician_id': 'T01', 'slot': '11:00-13:00'}
- **Reason**  Repair details or preferred time remain unclear.
- **Status**  human_review
- **Passed**  True

## Case 5 · 20261229-V05

- **Inputs**  ['3', 'Water purifier leaking, near Lotus Gate, 09:00-11:00']
- **Initial**  {'slot': '11:00-13:00', 'status': 'booked', 'appliance': 'water purifier', 'technician_id': 'T02'}
- **Expected**  Offer alternatives and hold the original.
- **Actual**  We'll keep the booking while we look. Please share the appliance problem, a nearby landmark and your preferred start and end time. / No qualified technician is free for the requested window 09:00-11:00. Your booking is held. Choose 16:00-18:00.
- **Route**  calling → customer | customer → calling → detail → customer | customer → calling → detail → decision → schedule → customer
- **Database**  3 responses, 3 Mongo decisions, visit clarifying, review none, suppressed False, retry None, assignment {'technician_id': 'T02', 'slot': '11:00-13:00'}
- **Reason**  No qualified technician is free for the requested window 09:00-11:00.
- **Status**  alternatives
- **Passed**  True

## Case 6 · 20261229-V06

- **Inputs**  ['1', 'There is a burning smell from the appliance.']
- **Initial**  {'slot': '11:00-13:00', 'status': 'booked', 'appliance': 'microwave', 'technician_id': 'T03'}
- **Expected**  Stop and urgently escalate.
- **Actual**  Thanks for confirming. Please share the appliance problem, a nearby landmark and your preferred start and end time. / Urgent appliance report. Immediate human review required. A specialist will review your case.
- **Route**  calling → customer | customer → calling → detail → customer | customer → calling → human
- **Database**  3 responses, 3 Mongo decisions, visit review, review 2, suppressed False, retry None, assignment {'technician_id': 'T03', 'slot': '11:00-13:00'}
- **Reason**  Urgent appliance report. Immediate human review required.
- **Status**  human_review
- **Passed**  True

## Case 7 · 20261229-V07

- **Inputs**  ['How much will the repair cost?']
- **Initial**  {'slot': '14:00-16:00', 'status': 'booked', 'appliance': 'air conditioner', 'technician_id': 'T01'}
- **Expected**  Retrieve the fee, decline an exact cost and escalate.
- **Actual**  The mock visit fee is INR 200 and includes inspection. It is not a final repair quote. Parts and labour require a separate estimate after inspection. The final repair cost is unavailable. I will refer this to a human.
- **Route**  calling → customer | customer → calling → faq → human
- **Database**  2 responses, 2 Mongo decisions, visit review, review 3, suppressed False, retry None, assignment {'technician_id': 'T01', 'slot': '14:00-16:00'}
- **Reason**  FAQ does not resolve the question.
- **Status**  human_review
- **Passed**  True

## Case 8 · 20261229-V08

- **Inputs**  ['Do not call me again.']
- **Initial**  {'slot': '14:00-16:00', 'status': 'booked', 'appliance': 'washing machine', 'technician_id': 'T02'}
- **Expected**  Persist opt-out and refuse a new call.
- **Actual**  We will not call again. Your appointment is unchanged.
- **Route**  calling → customer | customer → calling → end
- **Database**  2 responses, 2 Mongo decisions, visit booked, review none, suppressed True, retry None, assignment {'technician_id': 'T02', 'slot': '14:00-16:00'}
- **Reason**  Customer withdrew calling consent.
- **Status**  opted_out
- **Passed**  True
