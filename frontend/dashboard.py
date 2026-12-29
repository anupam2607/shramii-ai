import os
from html import escape as esc
from uuid import uuid4

import httpx
import streamlit as st

st.set_page_config(page_title="Shramii | Visit desk", page_icon="🛠", layout="wide")
API = os.getenv("API_URL", "http://127.0.0.1:8000")
st.html("""<style>
[data-testid=stHeader]{background:transparent}
[data-testid=stSidebar]{background:#102d3c}
[data-testid=stSidebar] *{color:#eff8fa}
[data-testid=stSidebar] button p{color:#143a4b}
[data-testid=stSidebar] [role=radiogroup]{gap:12px}
[data-testid=stSidebar] [role=radiogroup] label{padding:6px 10px;border-radius:8px}
[data-testid=stSidebar] [role=radiogroup] label:has(input:checked){background:#205464}
[data-testid=stSidebar] [role=radiogroup] label p{font-size:15px}
[data-testid=stMainBlockContainer]{max-width:1380px;padding:38px 4% 50px}
[data-testid=stVerticalBlock]{gap:13px}
h1{font-size:32px!important;letter-spacing:-1px;padding:0 0 12px!important}
h2{font-size:21px;letter-spacing:-.4px}h3{font-size:17px}
.eyebrow{font-size:11px;font-weight:700;color:#087568;letter-spacing:1.6px;text-transform:uppercase}
.tile{padding:16px 18px;background:white;border:1px solid #e1e9ec;border-radius:11px}
.tile b{display:block;font-size:29px;letter-spacing:-1px}
.tile span,.muted{font-size:13px;color:#506474}
.board{display:grid;grid-template-columns:110px repeat(3,1fr);gap:8px;align-items:stretch;margin-bottom:12px}
.seat{padding:12px 13px;border-radius:7px;background:white;border:1px solid #dce5ea;border-left:4px solid #8aa3b8;font-size:14px}
.slot{font-size:13px;color:#40576a;align-self:center;font-weight:600}
.tech{font-size:15px;padding:6px 4px}.review{border-left-color:#c34734;background:#fff4ef}
.confirmed,.replacement{border-left-color:#128571;background:#ecf9f5}
.rescheduled{border-left-color:#395abc;background:#edf2ff}.clarifying{border-left-color:#d4a139;background:#fffae9}
.bubble{max-width:89%;padding:11px 16px;margin:7px 0;background:white;border:1px solid #e0e7eb;border-radius:12px;font-size:15px}
.mine{background:#e0f3ee;margin-left:auto;border-color:#c9e8df}
</style>""")


def api(path, payload=None):
    try:
        r = httpx.request(
            "GET" if payload is None else "POST", API + path, json=payload, timeout=180
        )
        if not r.is_success:
            st.error(str(r.json().get("detail", "Request failed")))
            st.stop()
        return r.json()
    except httpx.HTTPError:
        st.error("Visit API is unreachable. Check the API service, then refresh.")
        st.stop()


def send(path, data):
    result = api(path, dict(data, event_id=str(uuid4())))
    st.session_state.notice = result.get("reply", "Saved.")
    st.rerun()


pages = [
    "Overview",
    "Calling Simulator",
    "AI Detail Extraction",
    "Technician Schedule",
    "Waiting List",
    "Human Review Queue",
    "RAG Assistant",
    "Agent Execution Logs",
    "Test Case Results",
]
with st.sidebar:
    st.markdown("## Shramii  /  AI")
    st.caption("REPAIR OPERATIONS")
    page = st.radio("Workspace", pages, label_visibility="collapsed")
    st.divider()
    st.caption("Simulation only · No outbound calls")
health = api("/health")
with st.sidebar:
    st.caption(f"Extraction · {health['provider']}  /  E5 + FAISS")
    if st.button("Refresh data", width="stretch"):
        st.rerun()

st.html(f'<div class="eyebrow">Visit desk &nbsp; / &nbsp; {health["tomorrow"]} &nbsp; IST</div>')
st.title(page)
if "notice" in st.session_state:
    st.success(st.session_state.pop("notice"))
if health["pending_documents"]:
    st.warning(f"{health['pending_documents']} events pending document delivery.")
visits = api("/visits")
if not visits:
    st.info("Tomorrow's fixtures have not been prepared. Existing opt-outs are preserved.")
    if st.button("Prepare tomorrow's mock visits", type="primary"):
        api("/demo/seed", {})
        st.rerun()
    st.stop()


def select(label):
    opts = {v["id"]: v for v in visits}
    key = st.selectbox(
        label,
        list(opts),
        format_func=lambda x: f"{x[-3:]}  ·  {opts[x]['name']}  /  {opts[x]['appliance']}",
        key=page,
    )
    return opts[key]


def board():
    schedule = api("/schedule/tomorrow")
    techs = api("/technicians")
    seats = {(v["slot"], v["technician_id"]): v for v in schedule}
    html = '<div class="board"><div></div>'
    for t in techs:
        html += f'<div class="tech"><b>{esc(t["name"])}</b> &nbsp; <span class="muted">{t["id"]}</span></div>'
    for slot in health["slots"]:
        html += f'<div class="slot">{slot}</div>'
        for t in techs:
            v = seats.get((slot, t["id"]))
            if v:
                html += f'<div class="seat {v["status"]}"><b>{esc(v["customer"])}</b><br><span class="muted">{v["appliance"].title()} · {v["status"].title()}</span></div>'
            else:
                html += '<div class="seat muted">Available</div>'
    st.html(html + "</div>")
    return schedule


def tiles(items):
    cols = st.columns(4)
    for i, (k, v) in enumerate(items):
        cols[i % 4].html(f'<div class="tile"><span>{k}</span><b>{v}</b></div>')


if page == pages[0]:
    logs = api("/logs")
    count = lambda status: sum(v["status"] == status for v in visits)
    used = len(api("/schedule/tomorrow"))
    cap = sum(len(x["slots"]) for x in api("/technicians"))
    tiles(
        [
            ("Active appointments", used),
            ("Confirmed", count("confirmed")),
            ("Cancelled", count("cancelled")),
            ("Rescheduled", count("rescheduled")),
            ("No-answer events", sum(e["kind"] == "no_answer" for e in logs)),
            ("Open handoffs", sum(not h["resolution"] for h in api("/handoffs"))),
            ("Replacements", count("replacement")),
            ("Utilization", f"{used}/{cap}"),
        ]
    )
    st.subheader("Tomorrow by technician")
    board()

elif page == pages[1]:
    v = select("Choose a visit")
    s = v["latest"] or {}
    st.caption(
        f"{v['status'].upper()}   /   {v['slot'] or 'No slot'}   /   {v['technician_id'] or 'Unassigned'}   /   {s.get('call_status', 'Not started')}"
    )
    left, right = st.columns([1.6, 1])
    with left:
        html = ""
        for m in s.get("conversation_history", []):
            css = "mine" if m["role"] != "agent" else ""
            html += f'<div class="bubble {css}"><span class="eyebrow">{m["role"]}</span><br>{esc(m["text"])}</div>'
        if html:
            st.html(html)
        else:
            st.info("Start a simulated call to see the conversation.")
        if s.get("target") in ("customer", "human"):
            with st.form("reply", clear_on_submit=True):
                msg = st.text_input(
                    "Customer reply · English or Hindi",
                    placeholder="Enter details, a question or a custom key",
                )
                if st.form_submit_button("Send reply", type="primary") and msg.strip():
                    send(
                        "/calls/respond", {"visit_id": v["id"], "after": s["event_id"], "text": msg}
                    )
    with right:
        st.subheader("Call controls")
        if v["do_not_call"]:
            st.warning("Contact stopped by customer")
        elif v["status"] == "cancelled":
            st.info("Appointment cancelled")
        elif s.get("target") == "human":
            st.warning("Paused for support. Only opt-out is accepted here.")
        elif s.get("target") != "customer":
            if st.button("Start call", type="primary", width="stretch"):
                send("/calls/start", {"visit_id": v["id"]})
        else:
            for key, label in enumerate(["Confirm", "Cancel", "Reschedule"], 1):
                if st.button(f"{key}   ·   {label}", width="stretch"):
                    send(
                        "/calls/respond",
                        {"visit_id": v["id"], "text": str(key), "after": s["event_id"]},
                    )
            if st.button("No answer", width="stretch"):
                send("/calls/no-answer", {"visit_id": v["id"], "after": s["event_id"]})
        if s:
            st.caption(" → ".join(s["route"]))
            st.write(s["decision_reason"])
            if s["retry_at"]:
                st.caption("Retry due " + s["retry_at"])
            if s["replacement"]:
                st.success(s["replacement"]["reason"])
            if s["extracted_details"]:
                st.json(s["extracted_details"], expanded=False)

elif page == pages[2]:
    st.caption("Preview extraction without modifying a booking.")
    left, right = st.columns(2)
    with left:
        msg = st.text_area(
            "Original customer message",
            "Mera fridge cooling nahi kar raha hai, ghar SBI bank ke paas hai, kal subah 10 se 12 baje aa jana.",
            height=145,
        )
        if st.button("Extract details", type="primary"):
            st.session_state.preview = (msg, api("/details/extract", {"text": msg}))
    if "preview" in st.session_state:
        original, d = st.session_state.preview
        left.write(original)
        left.caption(
            f"Language · {d['language']}   /   Missing · {', '.join(d['missing_fields']) or 'none'}"
        )
        right.json(d)

elif page == pages[3]:
    st.caption(
        "Red indicates human review. Amber means clarification. Green marks confirmed visits or accepted replacements."
    )
    schedule = board()
    if st.button("Check released slots"):
        r = api("/schedule/generate", {})
        st.session_state.notice = f"{len(r['replacements'])} additional replacements."
        st.rerun()
    st.dataframe(
        [{k: v[k] for k in ("technician_id", "slot", "customer", "reason")} for v in schedule],
        hide_index=True,
        width="stretch",
    )

elif page == pages[4]:
    st.caption(
        "First eligible customer by queue rank. A booking requires prior acceptance of the exact window."
    )
    for w in api("/waiting-list"):
        with st.container(border=True):
            a, b, c = st.columns([1.3, 1.7, 1])
            a.markdown(f"**{w['rank']:02}   /   {w['name']}**")
            a.caption(w["appliance"].title())
            b.write("  ·  ".join(w["accepted_slots"]) or "No window accepted")
            c.write("Suppressed" if w["do_not_call"] else w["booked_visit"] or "Waiting")

elif page == pages[5]:
    hs = api("/handoffs")
    if not hs:
        st.info("No reviews yet.")
    for h in hs:
        with st.container(border=True):
            st.markdown(
                f"**{h['name']}  ·  {h['appliance'].title()}**   /   {h['urgency'].upper()}   /   #{h['id']}"
            )
            st.write(h["reason"])
            if h["resolution"]:
                st.caption("Reviewed · " + h["resolution"])
            else:
                a, b = st.columns([2, 1])
                action = a.selectbox(
                    "Operator decision",
                    ["keep", "continue", "cancel"],
                    format_func={
                        "keep": "Retain booking after review",
                        "continue": "Ask customer for more details",
                        "cancel": "Cancel with explicit customer consent",
                    }.get,
                    key=f"act{h['id']}",
                    label_visibility="collapsed",
                )
                if b.button("Resolve and resume", key=f"res{h['id']}", type="primary"):
                    send(f"/handoffs/{h['id']}/resolve", {"action": action})

elif page == pages[6]:
    v = select("Ask in a visit thread")
    s = v["latest"] or {}
    st.caption(
        "Answers quote the service handbook. Unsupported questions pause the call for support."
    )
    if s.get("target") == "customer":
        q = st.text_input("Question", "What are your service hours?")
        if st.button("Ask from handbook", type="primary"):
            send("/faq/ask", {"visit_id": v["id"], "after": s["event_id"], "text": q})
    elif not v["do_not_call"] and v["status"] != "cancelled" and s.get("target") != "human":
        if st.button("Start a call"):
            send("/calls/start", {"visit_id": v["id"]})
    elif not s.get("faq"):
        st.info("This thread is paused or closed. Choose an active call.")
    if s.get("faq"):
        a = s["faq"]
        st.markdown("**" + a["question"] + "**")
        (st.warning if a["fallback"] else st.info)(a["answer"])
        st.caption("Human review" if a["fallback"] else "Answered · " + ", ".join(a["sources"]))
        st.dataframe(
            a["evidence"],
            hide_index=True,
            width="stretch",
            column_order=["source", "score", "answer"],
        )
        with st.expander("Read retrieved passages"):
            for p in a["evidence"]:
                st.write(p["source"], p["answer"])

elif page == pages[7]:
    logs = api("/logs")
    tab, db = st.tabs(["Agent events", "Database evidence"])
    with tab:
        if logs:
            st.dataframe(
                [{**x, "route": " → ".join(x["route"])} for x in logs],
                hide_index=True,
                width="stretch",
            )
        else:
            st.info("No call attempts yet.")
    with db:
        e = api("/evidence")
        left, right = st.columns(2)
        left.markdown("**PostgreSQL · live columns**")
        left.dataframe(e["tables"], hide_index=True, width="stretch")
        left.code(
            "SELECT technician_id,slot,visit_id FROM schedule\nWHERE active AND day =\n (now() AT TIME ZONE 'Asia/Kolkata')::date + 1\nORDER BY technician_id,slot;",
            language="sql",
        )
        left.dataframe(api("/schedule/tomorrow"), hide_index=True, height=180)
        right.markdown("**MongoDB · latest escalation**")
        right.code("db.agent_decisions.find({requires_human:true})", language="javascript")
        if e["document"]:
            right.json(e["document"], expanded=1)
        else:
            right.caption("No escalation stored.")

else:
    items = api("/demo/results")
    st.caption(
        "The demo sends mock inputs to the ten seeded visits. Run on a fresh fixture. Saved case outcomes are snapshots."
    )
    if st.button("Run demo", type="primary"):
        api("/demo/run", {})
        st.rerun()
    if not items:
        st.info("No scenarios recorded for tomorrow.")
    else:
        st.subheader(f"{sum(i['passed'] for i in items)} of {len(items)} recorded cases passed")
        for i in items:
            with st.expander(
                f"{'PASS' if i['passed'] else 'FAIL'}   /   {i['id']:02}   ·   {i['expected']}"
            ):
                st.write(i["actual"])
                st.caption(i["route"])
                st.write(i["database"])
                st.json(i, expanded=False)
