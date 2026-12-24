import unittest
from datetime import datetime

from scripts.calendar_sync import Calendar, LOCAL, build


def parse(body):
    source = "BEGIN:VCALENDAR\nVERSION:2.0\n" + body + "\nEND:VCALENDAR\n"
    return build(source.encode(), datetime(2026, 12, 24, tzinfo=LOCAL))


class CalendarTests(unittest.TestCase):
    def test_repeated_export_url(self):
        events, raw = parse(r"""BEGIN:VEVENT
UID:workshop
DTSTART:20270112T230000Z
DESCRIPTION:Details https://example.org/post/\nhttps://example.org/post/
END:VEVENT""")
        self.assertEqual(events[0]["description"], "Details https://example.org/post/")
        self.assertEqual(raw.count(b"https://example.org/post/"), 1)

    def test_empty_and_invalid(self):
        self.assertEqual(parse("")[0], [])
        with self.assertRaises(ValueError):
            build(b"<html>error</html>", datetime.now(LOCAL))

    def test_all_day_and_privacy(self):
        events, raw = parse("""BEGIN:VEVENT
UID:sale
DTSTART;VALUE=DATE:20260912
SUMMARY:Sale
ATTENDEE:mailto:guest@example.com
END:VEVENT
BEGIN:VEVENT
UID:secret
DTSTART;VALUE=DATE:20260915
CLASS:PRIVATE
SUMMARY:Secret
END:VEVENT""")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["end"], "2026-09-13T00:00:00-04:00")
        self.assertNotIn(b"guest", raw)
        self.assertNotIn(b"Secret", raw)
        self.assertEqual(len(Calendar.from_ical(raw).walk("VEVENT")), 1)

    def test_exceptions_and_daylight_saving(self):
        events, _ = parse("""BEGIN:VEVENT
UID:meetings
DTSTART;TZID=America/New_York:20270307T180000
DTEND;TZID=America/New_York:20270307T190000
RRULE:FREQ=WEEKLY;COUNT=5
EXDATE;TZID=America/New_York:20270321T180000
SUMMARY:Meeting
END:VEVENT
BEGIN:VEVENT
UID:meetings
RECURRENCE-ID;TZID=America/New_York:20270328T180000
DTSTART;TZID=America/New_York:20270329T190000
DTEND;TZID=America/New_York:20270329T200000
SUMMARY:Moved
END:VEVENT
BEGIN:VEVENT
UID:meetings
RECURRENCE-ID;TZID=America/New_York:20270404T180000
DTSTART;TZID=America/New_York:20270404T180000
STATUS:CANCELLED
END:VEVENT""")
        self.assertEqual(sorted(e["start"] for e in events), [
            "2027-03-07T18:00:00-05:00", "2027-03-14T18:00:00-04:00",
            "2027-03-29T19:00:00-04:00"])
        self.assertEqual(len({e["id"] for e in events}), 3)

    def test_stable_id_when_rescheduled(self):
        body = "BEGIN:VEVENT\nUID:a\nDTSTART:20270101T150000Z\nEND:VEVENT"
        self.assertEqual(parse(body)[0][0]["id"], parse(body.replace("15", "16"))[0][0]["id"])
