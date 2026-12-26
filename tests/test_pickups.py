import json
import unittest
from datetime import date, timedelta
from pathlib import Path

from scripts.calendar_sync import Calendar, build_pickups


class PickupTests(unittest.TestCase):
    def setUp(self):
        self.schedule = json.loads(Path("data/pickups.json").read_text(encoding="utf-8"))
        self.rows, self.raw = build_pickups(self.schedule)
        self.events = Calendar.from_ical(self.raw).walk("VEVENT")

    def test_2027_city_calendar(self):
        # Fort Wayne's Week A Fridays, adjusted for the city's five service delays.
        rows = [r for r in self.rows if r["date"].startswith("2027-")]
        self.assertEqual(len(rows), 53)
        days = [date.fromisoformat(r["date"]) for r in rows]
        saturdays = {"01-02", "01-23", "06-05", "09-11", "11-27"}
        self.assertEqual({d.strftime("%m-%d") for d in days if d.weekday() == 5}, saturdays)
        fridays = [d - timedelta(days=bool(r["holiday"])) for d, r in zip(days, rows)]
        self.assertEqual(fridays, [date(2027, 1, 1) + timedelta(weeks=i) for i in range(53)])
        self.assertEqual([r["date"][5:] for r in rows if r["recycling"]], [
            "01-08", "01-23", "02-05", "02-19", "03-05", "03-19", "04-02", "04-16",
            "04-30", "05-14", "05-28", "06-11", "06-25", "07-09", "07-23", "08-06",
            "08-20", "09-03", "09-17", "10-01", "10-15", "10-29", "11-12", "11-27",
            "12-10", "12-24",
        ])

    def test_site_and_subscription_agree(self):
        self.assertEqual(len(self.rows), len(self.events))
        self.assertEqual(len({e["UID"] for e in self.events}), len(self.rows))
        for row, event in zip(self.rows, self.events):
            self.assertEqual(event.start, date.fromisoformat(row["date"]))
            self.assertEqual(event.end, event.start + timedelta(days=1))
            self.assertEqual(event["TRANSP"], "TRANSPARENT")
            self.assertEqual("recycling" in event["SUMMARY"], row["recycling"])
            if row["holiday"]:
                self.assertIn(row["holiday"], event["DESCRIPTION"])

    def test_reschedule_keeps_uid_and_cycle(self):
        rows, raw = build_pickups({**self.schedule, "holiday_delays": {}})
        self.assertEqual([r["recycling"] for r in rows], [r["recycling"] for r in self.rows])
        self.assertEqual([e["UID"] for e in Calendar.from_ical(raw).walk("VEVENT")],
                         [e["UID"] for e in self.events])

    def test_delay_key_must_be_a_scheduled_friday(self):
        with self.assertRaises(ValueError):
            build_pickups({**self.schedule, "holiday_delays": {"2027-01-18": "MLK Day"}})
