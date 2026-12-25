"""Publish the exact issue snapshot approved by a board reviewer."""
import json
import os
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import urlopen

import caldav
from icalendar import Calendar, Event

from scripts.calendar_sync import LOCAL, UTC, SOURCE, build
from .review import authorized, duplicate, github, validate

TARGET = "IVCA Community Events"
HOST = "caldav.fastmail.com"


def resource(uid, event, start, end, now):
    calendar = Calendar()
    calendar.add("version", "2.0")
    calendar.add("prodid", "-//IVCA//Board reviewed events//EN")
    item = Event()
    item.add("uid", uid + "@indianvillagefw.org")
    item.add("dtstamp", now.astimezone(UTC))
    item.add("dtstart", start.astimezone(UTC))
    item.add("dtend", end.astimezone(UTC))
    item.add("summary", event["title"])
    item.add("location", event["location"])
    item.add("description", "Details from The Waynedale News: " + event["source"])
    item.add("url", event["source"])
    calendar.add_component(item)
    return calendar.to_ical().decode()


def create(client, uid, data):
    # Fastmail publishes the principal path for each login. Avoid root redirects.
    print("CalDAV step: discover calendars")
    principal = client.principal(url="/dav/principals/user/" + quote(client.username, safe="@") + "/")
    calendars = [c for c in principal.calendars() if c.name == TARGET]
    print("CalDAV step: target matches", len(calendars))
    if len(calendars) != 1:
        raise RuntimeError("Expected exactly one IVCA Community Events calendar")
    url = str(calendars[0].url).rstrip("/") + "/" + uid + ".ics"
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in (HOST, HOST + ":443") or parts.query or parts.fragment:
        raise RuntimeError("Unexpected Fastmail calendar URL")
    print("CalDAV step: create event")
    result = client.put(url, data.encode("utf-8"), {"Content-Type": "text/calendar; charset=utf-8", "If-None-Match": "*"})
    print("CalDAV step: creation status", int(result.status))
    if result.status != 201:
        raise RuntimeError("Fastmail did not confirm a new resource. Check for an existing event.")


def publish(payload):
    reviewers = {"luapgnibrof"} | {name.strip().lower() for name in
                                    os.getenv("BOARD_APPROVERS", "").split(",") if name.strip()}
    if not authorized(payload, reviewers):
        print("No authorized approval.")
        return
    return publish_issue(payload["issue"])


def publish_issue(issue, close=True):
    path = f"/issues/{int(issue['number'])}"

    def notify(message):
        github(path + "/comments", {"body": message})

    now = datetime.now(LOCAL)
    try:
        marker, event, start, end = validate(issue["body"], now)
    except ValueError:
        notify("No event added. Check the JSON, title, location, article URL, future date and both "
               "24-hour times. Edit the issue and post a new approval.")
        return

    user = os.getenv("FASTMAIL_USERNAME", "").strip()
    password = os.getenv("FASTMAIL_CALDAV_PASSWORD", "").strip()
    if not user or not password:
        notify("Calendar delivery is not configured. Set the Fastmail secrets and approve again.")
        return
    with urlopen(SOURCE, timeout=30) as response:
        existing, _ = build(response.read(), now)
    if duplicate(event, existing):
        notify("Possible duplicate on the public calendar. Check the date and venue before proceeding.")
        return
    current = github(path)
    if current["state"] != "open" or current["body"] != issue["body"]:
        notify("The proposal changed after approval. Review it again before posting a fresh approval.")
        return
    uid = "waynedale-" + marker
    data = resource(uid, event, start, end, now)
    try:
        with caldav.DAVClient(url="https://" + HOST + "/", username=user, password=password,
                              timeout=25, auth_type="basic", enable_rfc6764=False) as client:
            create(client, uid, data)
    except Exception as error:
        # Never expose response bodies, calendar paths or login data in public logs.
        print("CalDAV step failed:", type(error).__name__)
        notify("Fastmail did not confirm creation. Check the calendar and workflow settings before retrying.")
        raise RuntimeError("Calendar creation unconfirmed") from None
    if not close:
        return True
    notify("Added to IVCA Community Events. The website will refresh on its next scheduled build.")
    github(path, {"state": "closed", "state_reason": "completed"}, method="PATCH")


if __name__ == "__main__":
    publish(json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()))
