"""Prepare plain-text Facebook copy for IVCA board review."""
from datetime import datetime, timedelta

from scripts.calendar_sync import LOCAL

GROUP = "https://www.facebook.com/groups/1337517952931683/"
EVENTS = "https://indianvillagefw.org/events/"


def when(event):
    start, end = (datetime.fromisoformat(event[k]).astimezone(LOCAL)
                  for k in ("start", "end"))
    day = "%A, %B %-d, %Y"
    hour = "%-I:%M %p"
    if event["allday"]:
        last = end - timedelta(days=1)
        return start.strftime(day) + (" – " + last.strftime(day) if last.date() > start.date() else "")
    label = start.strftime(day + " at " + hour)
    if end > start:
        label += " – " + end.strftime(hour if end.date() == start.date() else day + " at " + hour)
    return label + " ET"


def post(event, days):
    title = " ".join(event["title"].split())
    intro = {1: "Tomorrow", 7: "One week from today"}.get(days)
    lines = [f"{intro} — {title}" if intro else title, when(event)]
    if event["location"].strip():
        lines.append(event["location"].strip())
    if event["description"].strip():
        lines.extend(["", event["description"].strip()])
    lines.extend(["", EVENTS + "#event-" + event["id"]])
    return "\n".join(lines)


def drafts(events, today, offsets=(7, 1)):
    posts = []
    for event in sorted(events, key=lambda item: datetime.fromisoformat(item["start"])):
        start = datetime.fromisoformat(event["start"]).astimezone(LOCAL)
        days = (start.date() - today).days
        if days in offsets:
            posts.append(post(event, days))
    if not posts:
        return None
    subject = f"IVCA Facebook drafts for {today:%B %-d, %Y} ({len(posts)})"
    intro = ("Please review the dates and details before sharing. Copy each post separately. "
             "If posting later, update any relative dates.\nFacebook group: " + GROUP)
    return subject, "\n\n--------------------\n\n".join([intro, *posts])


if __name__ == "__main__":
    import argparse
    import json
    from datetime import date
    from pathlib import Path
    from urllib.request import urlopen

    from scripts.calendar_sync import SOURCE, build

    parser = argparse.ArgumentParser()
    parser.add_argument("--date", type=date.fromisoformat, help="Simulate a local date for preview only")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.date and args.output:
        parser.error("A simulated date cannot be used for delivery")
    now = datetime.now(LOCAL)
    with urlopen(SOURCE, timeout=30) as response:
        events, _ = build(response.read(), now)
    result = drafts(events, args.date or now.date())
    if not result:
        print("No drafts due.")
    elif args.output:
        args.output.write_text(json.dumps(result), encoding="utf-8")
    else:
        # Prefix untrusted event text so it cannot act as a runner command.
        print(json.dumps(result, ensure_ascii=False))
