"""The actions the agent can take. Each one is described to the model in config.json."""
import sqlite3
from datetime import datetime

import database


def spoken_time(starts_at):
    """'2026-12-24T13:00:00' -> 'Thursday, December 24 at 1 PM'"""
    when = datetime.fromisoformat(starts_at)
    hour = when.hour % 12 or 12
    return f"{when:%A, %B} {when.day} at {hour} {when:%p}"


def find_tenant(phone):
    """Look up a tenant by phone number.

    phone is a list of the groups of digits the caller said, like ["555", "010", "0101"].
    They are joined here because the model sometimes scrambles digits when it joins them.
    """
    digits = "".join(c for c in "".join(phone) if c.isdigit())[-10:]
    if len(digits) < 10:
        # People pause between groups of digits, so this is often only part of the number.
        return {"error": f"Incomplete number: only {len(digits)} of 10 digits. Wait for the "
                         "caller to say the rest, then look up all the groups together. "
                         "Do not say the tenant was not found."}
    with database.connect() as db:
        tenant = db.execute("SELECT * FROM tenants WHERE phone = ?", (digits,)).fetchone()
    if not tenant:
        return {"error": f"No tenant found with the number {' '.join(digits)}. Read these digits "
                         "back and ask the caller to say their number again. You cannot "
                         "look anyone up by name."}
    return {"tenant_id": tenant["id"], "name": tenant["name"], "address": tenant["address"]}


def check_open_times(trade, day=None):
    """Find up to three open visits for a trade, optionally on one day (YYYY-MM-DD)."""
    with database.connect() as db:
        slots = db.execute(
            "SELECT slots.id, slots.starts_at, technicians.name FROM slots "
            "JOIN technicians ON technicians.id = slots.technician_id "
            "WHERE technicians.trade = ? AND slots.starts_at > ? "
            "AND (? IS NULL OR date(slots.starts_at) = ?) "
            "AND slots.id NOT IN (SELECT slot_id FROM bookings WHERE status = 'booked') "
            "ORDER BY slots.starts_at LIMIT 3",
            (trade, datetime.now().isoformat(), day, day),
        ).fetchall()
    return {"open_times": [
        {"slot_id": s["id"], "time": spoken_time(s["starts_at"]), "technician": s["name"]}
        for s in slots
    ]}


def alert_on_call(problem, tenant_id=None, alert_id=None):
    """Alert the on-call person, even if we don't know who is calling yet.

    Pass alert_id to add details to an earlier alert instead of sending a new one.
    """
    with database.connect() as db:
        if alert_id is None:
            alert_id = db.execute(
                "INSERT INTO alerts (tenant_id, problem, created_at) VALUES (?, ?, ?)",
                (tenant_id, problem, datetime.now().isoformat()),
            ).lastrowid
        else:
            updated = db.execute(
                "UPDATE alerts SET problem = ?, tenant_id = COALESCE(?, tenant_id) WHERE id = ?",
                (problem, tenant_id, alert_id),
            ).rowcount
            if not updated:
                return {"error": f"There is no alert {alert_id}"}
        known = db.execute("SELECT tenant_id FROM alerts WHERE id = ?", (alert_id,)).fetchone()[0]
    result = {"alert_id": alert_id, "status": "The on-call person has been alerted"}
    if known is None:
        result["missing"] = "The alert does not say who is calling or where they live"
    return result


def book_repair(tenant_id, slot_id, problem, urgency):
    """Book a repair visit in an open slot."""
    try:
        with database.connect() as db:
            if not db.execute("SELECT 1 FROM tenants WHERE id = ?", (tenant_id,)).fetchone():
                return {"error": "Nothing was booked because the tenant_id is wrong. The time is "
                                 "still open. Use find_tenant with the caller's phone number, "
                                 "then book the same slot_id."}
            booking_id = db.execute(
                "INSERT INTO bookings (slot_id, tenant_id, problem, urgency) VALUES (?, ?, ?, ?)",
                (slot_id, tenant_id, problem, urgency),
            ).lastrowid
            slot = db.execute("SELECT starts_at FROM slots WHERE id = ?", (slot_id,)).fetchone()
    except sqlite3.IntegrityError:
        # The database refused: the slot is taken or doesn't exist.
        return {"error": "Nothing was booked. That time was just taken, or the slot_id "
                         "is wrong. Use check_open_times and offer another time."}
    return {"booking_id": booking_id, "time": spoken_time(slot["starts_at"])}


FUNCTION_MAP = {
    "find_tenant": find_tenant,
    "check_open_times": check_open_times,
    "alert_on_call": alert_on_call,
    "book_repair": book_repair,
}
