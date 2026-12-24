"""Checks for book_repair, using a temporary database.

Run: .venv/bin/python -m unittest test_booking
"""
import tempfile
import unittest
from pathlib import Path

import database
import repair_functions as repairs


class BookingTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, database, "DB_PATH", database.DB_PATH)
        database.DB_PATH = Path(folder.name) / "test.db"
        database.setup()
        self.slot = repairs.check_open_times("plumbing")["open_times"][0]

    def test_1_booking_is_saved_and_returned(self):
        result = repairs.book_repair(1, self.slot["slot_id"], "Leaking sink", "non_emergency")
        self.assertIn("booking_id", result)
        self.assertEqual(result["time"], self.slot["time"])
        problems = [b["problem"] for b in database.calendar()["bookings"]]
        self.assertIn("Leaking sink", problems)

    def test_2_booked_time_is_no_longer_offered(self):
        repairs.book_repair(1, self.slot["slot_id"], "Leaking sink", "non_emergency")
        offered = [t["slot_id"] for t in repairs.check_open_times("plumbing")["open_times"]]
        self.assertNotIn(self.slot["slot_id"], offered)

    def test_3_same_slot_cannot_be_booked_twice(self):
        first = repairs.book_repair(1, self.slot["slot_id"], "Leaking sink", "non_emergency")
        second = repairs.book_repair(2, self.slot["slot_id"], "Blocked drain", "non_emergency")
        self.assertIn("booking_id", first)
        self.assertIn("error", second)

    def test_4_invented_slot_is_refused(self):
        real = repairs.book_repair(1, self.slot["slot_id"], "Leaking sink", "non_emergency")
        invented = repairs.book_repair(1, 999999, "Leaking sink", "non_emergency")
        self.assertIn("booking_id", real)
        self.assertIn("error", invented)

    def test_5_unknown_tenant_is_not_reported_as_a_taken_slot(self):
        result = repairs.book_repair(0, self.slot["slot_id"], "Leaking sink", "non_emergency")
        self.assertIn("tenant_id", result["error"])
        self.assertNotIn("taken", result["error"])


if __name__ == "__main__":
    unittest.main()
