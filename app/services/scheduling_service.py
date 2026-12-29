from langsmith import traceable

from app.core.config import tomorrow
from app.core.exceptions import Conflict
from app.database.postgres import one, rows, run

ROSTER = """SELECT s.technician_id,t.name AS technician,s.slot,s.visit_id,
 c.name AS customer,v.appliance,v.status,s.reason
 FROM schedule s JOIN visits v ON s.visit_id=v.id
 JOIN technicians t ON t.id=s.technician_id JOIN customers c ON c.id=v.customer_id
 WHERE s.active AND s.day=:day ORDER BY s.technician_id,s.slot"""


def roster(db):
    return rows(db, ROSTER, day=tomorrow())


def booking(db, visit_id):
    return one(
        db, "SELECT technician_id,slot FROM schedule WHERE visit_id=:v AND active", v=visit_id
    )


def serialize_day(db, day):
    # A short lock serializes the select/release/refill sequence across processes.
    run(db, "SELECT pg_advisory_xact_lock(82017, cast(:day AS date)-date '2000-01-01')", day=day)


def options(db, day, appliance, visit):
    return rows(
        db,
        """SELECT a.technician_id,a.slot FROM technician_availability a
        JOIN technician_skills k USING(technician_id)
        WHERE a.day=:d AND k.appliance=:skill AND NOT EXISTS
        (SELECT 1 FROM schedule s WHERE s.day=a.day AND s.slot=a.slot AND s.technician_id=a.technician_id
        AND s.active AND s.visit_id<>:visit) ORDER BY a.slot,a.technician_id""",
        d=day,
        skill=appliance,
        visit=visit,
    )


def reserve(db, visit, day, appliance, choice, reason):
    run(
        db,
        """INSERT INTO schedule(visit_id,day,appliance,technician_id,slot,reason)
    VALUES(:visit,:day,:skill,:technician_id,:slot,:reason)""",
        visit=visit,
        day=day,
        skill=appliance,
        reason=reason,
        **choice,
    )


def refill(db, day, choice):
    # accepted_slots contains explicit standing consent for this day only.
    w = one(
        db,
        """SELECT w.* FROM waiting_list w JOIN customers c ON c.id=w.customer_id
        JOIN technician_skills k ON k.appliance=w.appliance
        WHERE w.day=:d AND w.booked_visit IS NULL AND NOT c.do_not_call
        AND k.technician_id=:technician_id AND :slot=ANY(w.accepted_slots)
        AND NOT EXISTS(SELECT 1 FROM visits v WHERE v.customer_id=w.customer_id AND v.day=w.day)
        ORDER BY w.rank,w.customer_id LIMIT 1 FOR UPDATE OF w""",
        d=day,
        **choice,
    )
    if not w:
        return None
    v = f"{day:%Y%m%d}-W{w['rank']:02}"
    run(
        db,
        "INSERT INTO visits(id,customer_id,day,appliance,status) VALUES(:id,:c,:d,:a,'replacement')",
        id=v,
        c=w["customer_id"],
        d=day,
        a=w["appliance"],
    )
    reason = f"FIFO rank {w['rank']} accepted {choice['slot']} and {choice['technician_id']} has the required skill."
    reserve(db, v, day, w["appliance"], choice, reason)
    run(
        db,
        "UPDATE waiting_list SET booked_visit=:id WHERE customer_id=:c AND day=:d",
        id=v,
        c=w["customer_id"],
        d=day,
    )
    return {"visit": v, "reason": reason}


def fill_open(db):
    day = tomorrow()
    serialize_day(db, day)
    # Fill only released positions. Untouched spare slots are reserved for moves.
    free = rows(
        db,
        """SELECT DISTINCT s.technician_id,s.slot FROM schedule s WHERE s.day=:d AND NOT s.active
        AND NOT EXISTS(SELECT 1 FROM schedule b WHERE b.active AND b.day=s.day AND b.slot=s.slot AND b.technician_id=s.technician_id)
        ORDER BY slot,technician_id""",
        d=day,
    )
    return [r for seat in free if (r := refill(db, day, seat))]


@traceable(name="transactional allocation")
def allocate(db, s):
    day = tomorrow()
    v = s["visit_id"]
    appliance = s["appliance"]
    serialize_day(db, day)
    old = booking(db, v)
    requested = s.get("preferred_time_slot")
    cancel = s["customer_intent"] == "cancel"
    if not cancel:
        available = options(db, day, appliance, v)
        choice = (
            old
            if old and old["slot"] == requested
            else next((x for x in available if x["slot"] == requested), None)
        )
        if not choice:
            alternatives = sorted(
                {x["slot"] for x in available if x != old and (not old or x["slot"] != old["slot"])}
            )
            return {
                "alternatives": alternatives,
                "reason": f"No qualified technician is free for the requested window {requested}.",
            }
        if s["customer_intent"] == "reschedule" and old == choice:
            return {
                "alternatives": sorted({x["slot"] for x in available if x["slot"] != requested}),
                "reason": "That is your existing slot. Please select a different time.",
            }
    released = old and (cancel or old != choice)
    if (
        released
        and run(db, "UPDATE schedule SET active=false WHERE visit_id=:v AND active", v=v).rowcount
        != 1
    ):
        raise Conflict("Booking changed. Refresh the visit.")
    if cancel:
        reason = (
            "Explicit cancellation released the appointment."
            if old
            else "Cancellation recorded. No active assignment remained."
        )
        status = "cancelled"
    else:
        status = "rescheduled" if released or s["customer_intent"] == "reschedule" else "confirmed"
        reason = f"{choice['technician_id']} is qualified for {appliance} and available at the agreed {requested} window."
        if not released and old:
            run(
                db,
                "UPDATE schedule SET reason=:reason WHERE visit_id=:v AND active",
                v=v,
                reason=reason,
            )
        else:
            reserve(db, v, day, appliance, choice, reason)
    run(db, "UPDATE visits SET status=:status WHERE id=:v", v=v, status=status)
    return {
        "status": status,
        "reason": reason,
        "replacement": refill(db, day, old) if released else None,
    }
