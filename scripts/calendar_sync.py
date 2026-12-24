"""Build the community calendar and a public, read-only subscription."""
import json
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

import recurring_ical_events
from icalendar import Calendar, Event

SOURCE = "https://user.fm/calendar/v1-75552bd63364b3003a3ee09ed31e15a6/IVCA%20Community%20Events.ics"
LOCAL = ZoneInfo("America/Indiana/Indianapolis")
UTC = timezone.utc


def local(value):
    if not isinstance(value, datetime):
        return datetime.combine(value, time.min, LOCAL)
    return value.astimezone(LOCAL) if value.tzinfo else value.replace(tzinfo=LOCAL)


def build(raw, now):
    source = Calendar.from_ical(raw)
    if source.name != "VCALENDAR" or source.walk("VFREEBUSY"):
        raise ValueError("Expected a full-details calendar")
    recurring = set()
    for item in source.walk("VEVENT"):
        if any(field in item for field in ("RRULE", "RDATE", "RECURRENCE-ID")):
            recurring.add(str(item.get("UID")))
        if item.errors or "UID" not in item or "DTSTART" not in item:
            raise ValueError("Incomplete calendar event")

    feed = Calendar()
    feed.add("prodid", "-//IVCA//Community Events//EN")
    feed.add("version", "2.0")
    feed.add("x-wr-calname", "IVCA Community Events")
    events = {}
    # Expand exceptions as well as regular occurrences within a rolling window.
    instances = recurring_ical_events.of(source, keep_recurrence_attributes=True).between(
        now - timedelta(days=366), now + timedelta(days=730)
    )
    for item in instances:
        if str(item.get("STATUS", "")).upper() == "CANCELLED":
            continue
        if str(item.get("CLASS", "PUBLIC")).upper() != "PUBLIC":
            continue
        start = local(item.start)
        all_day = not isinstance(item.start, datetime)
        end = local(item.end)
        if end <= start:
            end = start + timedelta(days=1) if all_day else start
        key = str(item["UID"])
        if key in recurring and "RECURRENCE-ID" in item:
            key += "/" + local(item.decoded("RECURRENCE-ID")).astimezone(UTC).isoformat()
        uid = str(uuid5(NAMESPACE_URL, key))
        if uid in events:
            continue
        title = str(item.get("SUMMARY", "")).strip() or "Community event"
        location = str(item.get("LOCATION", ""))
        description = str(item.get("DESCRIPTION", ""))
        # Fastmail may append the event URL to a description already ending in it.
        details, _, link = description.rstrip().rpartition("\n")
        if link.startswith("https://") and details.endswith(link):
            description = details
        events[uid] = dict(id=uid, title=title, location=location, description=description,
                           start=start.isoformat(), end=end.isoformat(), allday=all_day)

        # Only publish calendar fields intended for residents. No guests or alarms.
        event = Event()
        event.add("uid", uid + "@indianvillagefw.org")
        event.add("dtstamp", item.decoded("DTSTAMP", now))
        event.add("summary", title)
        event.add("dtstart", start.date() if all_day else start.astimezone(UTC))
        if end > start:
            event.add("dtend", end.date() if all_day else end.astimezone(UTC))
        if location:
            event.add("location", location)
        if description:
            event.add("description", description)
        if "SEQUENCE" in item:
            event.add("sequence", int(item["SEQUENCE"]))
        feed.add_component(event)
    return list(events.values()), feed.to_ical()


if __name__ == "__main__":
    with urlopen(SOURCE, timeout=30) as response:
        events, subscription = build(response.read(), datetime.now(LOCAL))
    Path("data/calendar.json").write_text(json.dumps({"events": events}), encoding="utf-8")
    Path("static/calendar.ics").write_bytes(subscription)
    print(f"Published {len(events)} calendar occurrences")
