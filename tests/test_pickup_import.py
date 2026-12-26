import unittest
from datetime import date, timedelta

from scripts.calendar_sync import build_pickups
from scripts.check_pickups import SCHEDULE, SOURCES, check_routes, extend, load


class AnnualCalendarTests(unittest.TestCase):
    def setUp(self):
        self.city = load(SOURCES / "2027.json")
        self.base = dict(first_recycling_friday="2026-12-25", through="2026-12-25",
                         holiday_delays={"2026-12-25": "Christmas Day"}, revised="2026-12-25",
                         city_calendar="https://www.cityoffortwayne.in.gov/DocumentCenter/View/10061")
        self.today = date(2026, 12, 26)

    def test_current_calendar_replay_and_no_duplicates(self):
        actual = extend(self.base, self.city, self.today)
        self.assertEqual(extend(actual, self.city, date(2027, 5, 1)), actual)
        deployed = load(SCHEDULE)
        rows = build_pickups(actual)[0]
        self.assertEqual(rows, build_pickups(deployed)[0][:len(rows)])
        self.assertEqual(rows[4], {"date": "2027-01-23", "recycling": True,
                                   "holiday": "Martin Luther King Jr. Day"})

    def test_fixture_only_leap_year_and_previous_dates(self):
        previous = extend(self.base, self.city, self.today)
        first = date(2028, 1, 7)
        fixture = dict(year=2028, city_calendar="https://www.cityoffortwayne.in.gov/DocumentCenter/View/99999",
                       week_a_fridays=[(first + timedelta(weeks=2*i)).strftime("%m-%d") for i in range(26)],
                       marked_holidays=["02-29"], service_holidays={"02-29": "Test holiday"})
        result = extend(previous, fixture, date(2027, 12, 20))
        self.assertEqual(result["through"], "2028-12-29")
        old = build_pickups(previous)[0]
        new = build_pickups(result)[0]
        self.assertEqual(new[:len(old)], old)
        self.assertEqual(len(new) - len(old), 52)
        self.assertEqual([r["date"] for r in new if r["holiday"] == "Test holiday"], ["2028-03-04"])

    def test_incomplete_or_inconsistent_source_cannot_extend(self):
        for changes in [
            {"week_a_fridays": self.city["week_a_fridays"][1:]},
            {"service_holidays": {"05-31": "Memorial Day"}},
            {"marked_holidays": [], "service_holidays": {}},
            {"marked_holidays": ["01-02"], "service_holidays": {"01-02": "Saturday"}},
            {"year": 2029}, {"city_calendar": "https://example.com/2027"},
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                extend(self.base, {**self.city, **changes}, self.today)
        current = extend(self.base, self.city, self.today)
        corrected = {**self.city, "city_calendar": self.city["city_calendar"] + "1"}
        with self.assertRaises(ValueError):
            extend(current, corrected, self.today)

    def test_zone_change_or_missing_point_stops_publication(self):
        streets = {"Road": {"section": [101]}}
        sites = [{"properties": {"HOUSE_NUMBER": 101, "STREET": "ROAD"},
                  "geometry": {"coordinates": [1, 1]}}]
        ring = [[0, 0], [0, 2], [2, 2], [2, 0], [0, 0]]
        zone = {"geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {"trash_day": "FRIDAY", "recycle_week": "A"}}
        self.assertEqual(check_routes(streets, sites, [zone]), 1)
        with self.assertRaises(ValueError):
            check_routes(streets, [], [zone])
        zone["properties"]["recycle_week"] = "B"
        with self.assertRaises(ValueError):
            check_routes(streets, sites, [zone])
