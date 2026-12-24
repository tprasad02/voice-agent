"""The company's records: tenants, technicians, their calendar and urgent alerts.

Everyone in here is invented. It all lives in repairs.db, a file on this computer.
Start over with fresh data:  .venv/bin/python database.py
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, time, timedelta
from pathlib import Path

DB_PATH = Path(__file__).with_name("repairs.db")
DAYS_AHEAD = 14
VISIT_HOURS = (8, 10, 13, 15)  # each visit is a two-hour window

SCHEMA = """
CREATE TABLE IF NOT EXISTS tenants (
    id INTEGER PRIMARY KEY, name TEXT, phone TEXT UNIQUE, address TEXT
);
CREATE TABLE IF NOT EXISTS technicians (
    id INTEGER PRIMARY KEY, name TEXT, trade TEXT
);
CREATE TABLE IF NOT EXISTS slots (
    id INTEGER PRIMARY KEY,
    technician_id INTEGER NOT NULL REFERENCES technicians(id),
    starts_at TEXT NOT NULL,
    UNIQUE (technician_id, starts_at)
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY,
    slot_id INTEGER NOT NULL REFERENCES slots(id),
    tenant_id INTEGER NOT NULL REFERENCES tenants(id),
    problem TEXT NOT NULL,
    urgency TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'booked'
);
-- The database itself refuses to double-book a slot. Cancelled bookings don't count.
CREATE UNIQUE INDEX IF NOT EXISTS one_booking_per_slot
    ON bookings (slot_id) WHERE status = 'booked';
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY,
    tenant_id INTEGER REFERENCES tenants(id),
    problem TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

TENANTS = [
    (1, "Maya Torres", "5550100101", "12 Alder Court, apartment 3B"),
    (2, "Sam Okafor", "5550100102", "12 Alder Court, apartment 5A"),
    (3, "Priya Nair", "5550100103", "48 Birch Lane, apartment 2C"),
    (4, "Leo Martin", "5550100104", "48 Birch Lane, apartment 7D"),
    (5, "Grace Kim", "5550100105", "9 Cedar Row, apartment 1A"),
]
TECHNICIANS = [
    (1, "Dana", "plumbing"),
    (2, "Omar", "heating"),
    (3, "Ruth", "electrical"),
    (4, "Felix", "general"),
]
# (technician, open slots to skip, tenant, problem): makes the calendar look used
EXISTING_JOBS = [
    (1, 0, 2, "Kitchen tap dripping"),
    (2, 1, 3, "Radiator not heating evenly"),
    (3, 0, 4, "Broken hallway light switch"),
    (4, 2, 5, "Cupboard door off its hinge"),
]


@contextmanager
def connect():
    """Open the database, save if everything worked, undo if anything failed."""
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def add_slots(db):
    """Give every technician weekday visit times for the next two weeks."""
    today = datetime.now().date()
    for offset in range(DAYS_AHEAD):
        day = today + timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        for hour in VISIT_HOURS:
            starts_at = datetime.combine(day, time(hour)).isoformat()
            db.executemany(
                "INSERT OR IGNORE INTO slots (technician_id, starts_at) VALUES (?, ?)",
                [(technician[0], starts_at) for technician in TECHNICIANS],
            )


def setup():
    """Create the database the first time, and keep the calendar two weeks ahead."""
    with connect() as db:
        db.executescript(SCHEMA)
        is_new = db.execute("SELECT COUNT(*) FROM tenants").fetchone()[0] == 0
        if is_new:
            db.executemany("INSERT INTO tenants VALUES (?, ?, ?, ?)", TENANTS)
            db.executemany("INSERT INTO technicians VALUES (?, ?, ?)", TECHNICIANS)
        add_slots(db)
        if not is_new:
            return
        now = datetime.now().isoformat()
        for technician_id, skip, tenant_id, problem in EXISTING_JOBS:
            slot = db.execute(
                "SELECT id FROM slots WHERE technician_id = ? AND starts_at > ? "
                "ORDER BY starts_at LIMIT 1 OFFSET ?",
                (technician_id, now, skip),
            ).fetchone()
            db.execute(
                "INSERT INTO bookings (slot_id, tenant_id, problem, urgency) "
                "VALUES (?, ?, ?, 'non_emergency')",
                (slot["id"], tenant_id, problem),
            )


def calendar():
    """Everything the calendar page shows."""
    with connect() as db:
        bookings = db.execute(
            "SELECT bookings.id, slots.starts_at, technicians.name AS technician, "
            "technicians.trade, tenants.name AS tenant, tenants.address, "
            "bookings.problem, bookings.urgency FROM bookings "
            "JOIN slots ON slots.id = bookings.slot_id "
            "JOIN technicians ON technicians.id = slots.technician_id "
            "JOIN tenants ON tenants.id = bookings.tenant_id "
            "WHERE bookings.status = 'booked' AND slots.starts_at >= ? "
            "ORDER BY slots.starts_at, technicians.id",
            (datetime.now().date().isoformat(),),
        ).fetchall()
        alerts = db.execute(
            "SELECT alerts.id, alerts.problem, alerts.created_at, tenants.name AS tenant, "
            "tenants.phone, tenants.address FROM alerts "
            "LEFT JOIN tenants ON tenants.id = alerts.tenant_id ORDER BY alerts.id DESC"
        ).fetchall()
    return {"bookings": [dict(b) for b in bookings], "alerts": [dict(a) for a in alerts]}


if __name__ == "__main__":
    DB_PATH.unlink(missing_ok=True)
    setup()
    print("Fresh database ready.")
