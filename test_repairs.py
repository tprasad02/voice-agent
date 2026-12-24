"""Checks for the finished actions. Run: .venv/bin/python -m unittest test_repairs"""
import tempfile
import unittest
from pathlib import Path

import database
import repair_functions as repairs


class RepairsTest(unittest.TestCase):
    def setUp(self):
        # Use a throwaway database so tests never touch your real one.
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, database, "DB_PATH", database.DB_PATH)
        database.DB_PATH = Path(folder.name) / "test.db"
        database.setup()

    def test_finds_tenant_however_the_number_is_written(self):
        self.assertEqual(repairs.find_tenant("+1 (555) 010-0101")["name"], "Maya Torres")

    def test_groups_of_digits_are_joined_in_order(self):
        self.assertEqual(repairs.find_tenant(["555", "010", "0101"])["name"], "Maya Torres")

    def test_unknown_number_is_an_error(self):
        self.assertIn("error", repairs.find_tenant("5559999999"))

    def test_part_of_a_number_is_reported_as_incomplete(self):
        for part in ("555", "010", "555010"):
            self.assertIn("Incomplete", repairs.find_tenant(part)["error"])

    def test_open_times_leave_out_booked_slots(self):
        with database.connect() as db:
            taken = {row["slot_id"] for row in db.execute("SELECT slot_id FROM bookings")}
        for trade in ("plumbing", "heating", "electrical", "general"):
            times = repairs.check_open_times(trade)["open_times"]
            self.assertEqual(len(times), 3)
            self.assertFalse(taken & {t["slot_id"] for t in times})

    def test_day_filter(self):
        self.assertEqual(repairs.check_open_times("plumbing", "2000-01-01")["open_times"], [])

    def test_alert_works_without_knowing_the_caller(self):
        repairs.alert_on_call("Ceiling coming down")
        self.assertEqual(database.calendar()["alerts"][0]["problem"], "Ceiling coming down")

    def test_caller_can_be_added_to_an_earlier_alert(self):
        alert_id = repairs.alert_on_call("Ceiling coming down")["alert_id"]
        repairs.alert_on_call("Ceiling coming down", tenant_id=1, alert_id=alert_id)
        alerts = database.calendar()["alerts"]
        self.assertEqual([a["tenant"] for a in alerts], ["Maya Torres"])

    def test_updating_a_missing_alert_is_an_error(self):
        self.assertIn("error", repairs.alert_on_call("Leak", alert_id=99))

    def test_setup_twice_does_not_duplicate_anything(self):
        before = database.calendar()
        database.setup()
        self.assertEqual(database.calendar(), before)

    def test_spoken_time(self):
        self.assertEqual(repairs.spoken_time("2026-12-24T13:00:00"),
                         "Thursday, December 24 at 1 PM")


if __name__ == "__main__":
    unittest.main()
