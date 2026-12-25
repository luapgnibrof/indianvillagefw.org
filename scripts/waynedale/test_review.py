import os
import unittest
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from icalendar import Calendar

from scripts.calendar_sync import LOCAL
from scripts.waynedale import approve
from scripts.waynedale.discover import scan
from scripts.waynedale.review import approval_command, authorized, duplicate, review_body, validate

SOURCE = "https://waynedalenews.com/2026/12/community-event/"
EXAMPLE = dict(title="Park cleanup", date="2090-06-02", start="09:00", end="12:00",
               source=SOURCE, location="Indian Village")


def parse(html):
    return scan(f"""<rss><channel><item><title>Community updates</title><link>{SOURCE}</link>
        <pubDate>Mon, 21 Dec 2026 06:00:00 +0000</pubDate>
        <description><![CDATA[{html}]]></description></item></channel></rss>""".encode(), date(2026, 12, 24))


def payload():
    return {"action": "created", "comment": {"body": "/approve", "user": {"login": "luapgnibrof"}},
            "issue": {"user": {"login": "github-actions[bot]"}, "state": "open", "number": 10,
                      "title": "[Event review] Park cleanup", "body": review_body(EXAMPLE)}}


class Discovery(unittest.TestCase):
    def test_dates(self):
        rows = parse("<p>Indian Village workshops on January 12, and Thursday, January 21, from 6 to 7 p.m., "
                     "and Saturday, January 16, from 10 to 11 a.m.</p>"
                     "<p>Applications open Monday, January 18, 2027. See workshops.</p>")
        self.assertEqual([(e["date"], e["start"]) for e in rows],
                         [("2027-01-12", "18:00"), ("2027-01-16", "10:00"), ("2027-01-21", "18:00")])

    def test_local_listings(self):
        rows = parse("<p>Waynedale<br>Lunch<br>When: Jan 2, 2027 from 9am to noon<br>Where: Park"
                     "<br>Concert<br>When: Jan 3 at 7 pm<br>Where: Church</p>")
        self.assertEqual([(x["title"], x["location"], x["end"]) for x in rows],
                         [("Lunch", "Park", "12:00"), ("Concert", "Church", "")])

    def test_not_events(self):
        self.assertFalse(parse("<p>Indian Village picnic on November 3, 2026 at noon</p>"))
        self.assertFalse(parse("<p>Tokio concert January 5, 2027 at noon</p>"))
        self.assertFalse(parse("<p>Waynedale recap posted January 5, 2027</p>"))

    def test_duplicate(self):
        row = dict(title="Park Cleanup!", start="2090-06-02T09:00:00-04:00",
                   location="", description="")
        self.assertTrue(duplicate(EXAMPLE, [row]))
        self.assertFalse(duplicate(dict(EXAMPLE, date="2090-06-03"), [row]))


class Review(unittest.TestCase):
    def test_gate(self):
        p = payload()
        self.assertFalse(authorized(p, {"other"}))
        for field, value in [("state", "closed"), ("user", {"login": "other"}), ("pull_request", {})]:
            p = payload()
            p["issue"][field] = value
            self.assertFalse(authorized(p, {"luapgnibrof"}))
        for comment in ["ok", "/approve please", "/reject"]:
            p = payload()
            p["comment"]["body"] = comment
            self.assertFalse(authorized(p, {"luapgnibrof"}))

    def test_email_snapshot(self):
        p = payload()
        p["comment"]["body"] = approval_command(p["issue"]["body"])
        self.assertTrue(authorized(p, {"luapgnibrof"}))
        self.assertFalse(authorized(p, {"other"}))
        p["issue"]["body"] = review_body(dict(EXAMPLE, location="Changed venue"))
        self.assertFalse(authorized(p, {"luapgnibrof"}))

    def test_invalid(self):
        for changes in [dict(location=""), dict(end="08:00"), dict(date="2001-12-01"),
                        dict(source="https://example.org/"), dict(title="x\nATTENDEE:me"),
                        dict(date="2027-03-14", start="02:30")]:
            with self.assertRaises(ValueError):
                validate(review_body(dict(EXAMPLE, **changes)), datetime(2026, 12, 24, tzinfo=LOCAL))

    def test_no_ambiguous_target(self):
        client = MagicMock(username="test@example.org")
        cal = SimpleNamespace(name=approve.TARGET, url="https://caldav.fastmail.com/dav/cal/")
        for choices in [[], [cal, cal], [SimpleNamespace(name=approve.TARGET, url="https://example.org/")]]:
            client.principal().calendars.return_value = choices
            with self.assertRaises(RuntimeError):
                approve.create(client, "test", "data")
        client.put.assert_not_called()

    @patch.dict(os.environ, FASTMAIL_USERNAME="test", FASTMAIL_CALDAV_PASSWORD="dummy")
    @patch.object(approve, "github")
    @patch.object(approve, "urlopen")
    @patch.object(approve.caldav, "DAVClient")
    def test_approval(self, dav, fetch, github):
        p = payload()
        fetch.return_value.__enter__.return_value.read.return_value = b"BEGIN:VCALENDAR\nVERSION:2.0\nEND:VCALENDAR\n"
        client = dav.return_value.__enter__.return_value
        client.username = "test@example.org"
        client.principal().calendars.return_value = [
            SimpleNamespace(name="Private", url="https://caldav.fastmail.com/private/"),
            SimpleNamespace(name=approve.TARGET, url="https://caldav.fastmail.com/dav/cal/")]
        client.put.return_value.status = 201
        github.return_value = dict(p["issue"], body="changed")
        approve.publish(p)
        dav.assert_not_called()
        github.return_value = p["issue"]
        approve.publish(p)
        client.put.assert_called_once()
        url, data, headers = client.put.call_args.args
        self.assertTrue(url.startswith("https://caldav.fastmail.com/dav/cal/waynedale-"))
        self.assertEqual(headers["If-None-Match"], "*")
        item = Calendar.from_ical(data).walk("VEVENT")[0]
        self.assertEqual(item.start.astimezone(LOCAL).hour, 9)
        self.assertEqual(item["summary"], EXAMPLE["title"])
        self.assertEqual(github.call_args.args[1]["state"], "closed")
