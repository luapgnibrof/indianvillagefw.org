import unittest
from datetime import date

from scripts.board_drafts import drafts, when
from tests.test_calendar import parse


class BoardDraftTests(unittest.TestCase):
    def setUp(self):
        self.events, _ = parse("""BEGIN:VEVENT
UID:sale
SUMMARY:Garage sale
DTSTART;VALUE=DATE:20270612
RRULE:FREQ=YEARLY;BYMONTH=6;BYDAY=2SA
LOCATION:Indian Village
DESCRIPTION:Visit participating homes.
END:VEVENT
BEGIN:VEVENT
UID:meeting
SUMMARY:Board meeting
DTSTART:20270606T220000Z
DTEND:20270606T230000Z
END:VEVENT
BEGIN:VEVENT
UID:cancelled
SUMMARY:Cancelled event
DTSTART;VALUE=DATE:20270612
STATUS:CANCELLED
END:VEVENT""")

    def test_combines_and_orders(self):
        subject, body = drafts(self.events, date(2027, 6, 5))
        self.assertIn("(2)", subject)
        self.assertLess(body.index("Tomorrow — Board meeting"), body.index("One week from today — Garage sale"))
        self.assertIn("6:00 PM – 7:00 PM ET", body)
        self.assertIn("Saturday, June 12, 2027\nIndian Village", body)
        self.assertIn("Visit participating homes.", body)
        self.assertEqual(body.count("/events/#event-"), 2)
        self.assertNotIn("Cancelled event", body)

    def test_quiet_days_and_next_year(self):
        self.assertIsNone(drafts(self.events, date(2027, 6, 12)))
        self.assertIsNone(drafts(self.events, date(2027, 6, 10)))
        self.assertIn("June 10, 2028", drafts(self.events, date(2028, 6, 9))[1])

    def test_exclusive_end(self):
        event = dict(start="2027-06-12T00:00:00-04:00", end="2027-06-14T00:00:00-04:00", allday=True)
        self.assertEqual(when(event), "Saturday, June 12, 2027 – Sunday, June 13, 2027")


class MailTests(unittest.TestCase):
    def test_envelope_and_quiet_day(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from scripts.mail_board import deliver

        env = {"FASTMAIL_USERNAME": "sender@example.org", "FASTMAIL_APP_PASSWORD": "dummy"}
        with TemporaryDirectory() as directory, patch.dict("os.environ", env), patch("smtplib.SMTP_SSL") as smtp:
            path = Path(directory) / "digest.json"
            deliver(path)
            smtp.assert_not_called()
            path.write_text(json.dumps(["IVCA drafts", "Reply to someone@example.com"]))
            deliver(path)
            server = smtp.return_value.__enter__.return_value
            server.send_message.assert_called_once()
            args, kwargs = server.send_message.call_args
            self.assertEqual(args[0]["To"], "board@indianvillagefw.org")
            self.assertEqual(kwargs["to_addrs"], ["board@indianvillagefw.org"])
            self.assertNotIn("dummy", args[0].as_string())
