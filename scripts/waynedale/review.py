"""GitHub review records. Never treat issue text as executable code."""
import hashlib
import json
import os
import re
from datetime import datetime
from urllib.request import Request, urlopen

from scripts.calendar_sync import LOCAL


def github(path, data=None, method=None):
    url = "https://api.github.com/repos/" + os.environ["GITHUB_REPOSITORY"] + path
    headers = {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
               "Content-Type": "application/json", "Accept": "application/vnd.github+json"}
    req = Request(url, data=json.dumps(data).encode() if data else None, headers=headers, method=method)
    with urlopen(req, timeout=30) as response:
        return json.load(response)


def issues():
    page = 1
    while True:
        results = github(f"/issues?state=all&per_page=100&page={page}")
        for issue in results:
            if "pull_request" not in issue and issue["user"]["login"] == "github-actions[bot]":
                yield issue
        if len(results) < 100:
            return
        page += 1


def valid_source(url):
    return re.fullmatch(r"https://waynedalenews\.com/\d{4}/\d{2}/[\w%-]+/?", url, re.ASCII)


def key(event):
    identity = [event[k] for k in ("source", "date", "title", "start")]
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:32]


def duplicate(event, calendar):
    def normalize(text):
        return re.sub(r"[^a-z0-9]", "", text.lower())
    for row in calendar:
        if row["start"][:10] != event["date"]:
            continue
        if normalize(event["title"]) == normalize(row["title"]):
            return True
        if event["start"] and row["start"][11:16] == event["start"]:
            if event["source"] in row["description"] or (
                    event["location"] and normalize(event["location"]) == normalize(row["location"])):
                return True
    return False


def review_body(event):
    return f"""<!-- ivca-waynedale:{key(event)} -->
[Check the Waynedale News article]({event['source']}) before approving.
This is a proposed event. Nothing has been added to Fastmail.

Edit the JSON below to correct the title, date, times and location. Use Fort Wayne time
in 24-hour format. Fill every field. Check the year, venue, audience and possible
duplicates. The website and Facebook drafts will include the approved event and source.
Keep private information out of this public issue.

```json
{json.dumps(event, indent=2, ensure_ascii=False)}
```

An authorized board reviewer can comment `/approve` on its own line as the entire
comment. Close without approval to dismiss. Only single-day timed events are supported.
"""


def approval_command(body):
    # Bind emailed approval to the complete reviewed issue, including the venue.
    return "/approve " + hashlib.sha256(body.replace("\r\n", "\n").encode()).hexdigest()


def authorized(payload, reviewers):
    issue = payload["issue"]
    return (payload["action"] == "created" and "pull_request" not in issue
            and issue["state"] == "open" and issue["user"]["login"] == "github-actions[bot]"
            and issue["title"].startswith("[Event review] ")
            and payload["comment"]["body"].strip() in ("/approve", approval_command(issue["body"]))
            and payload["comment"]["user"]["login"].lower() in reviewers)


def validate(body, now):
    marker = re.match(r"<!-- ivca-waynedale:([a-f0-9]{32}) -->", body)
    blocks = re.findall(r"^```json\s*\n(.*?)\n```\s*$", body.replace("\r", ""), re.M | re.S)
    if not marker or len(blocks) != 1:
        raise ValueError("Keep the original marker and one JSON block.")
    event = json.loads(blocks[0])
    if not isinstance(event, dict) or set(event) != {"title", "date", "start", "end", "location", "source"}:
        raise ValueError("Keep the six event fields.")
    for value in event.values():
        if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > 400:
            raise ValueError("Fill every field with one short line.")
    if not valid_source(event["source"]):
        raise ValueError("Expected a Waynedale News article URL.")
    def timestamp(field):
        text = event["date"] + " " + event[field]
        fmt = "%Y-%m-%d %H:%M"
        stamp = datetime.strptime(text, fmt).replace(tzinfo=LOCAL)
        if stamp.strftime(fmt) != text or stamp.replace(fold=1).utcoffset() != stamp.utcoffset():
            raise ValueError("Check local date and time.")
        return stamp
    start, end = timestamp("start"), timestamp("end")
    if not now < start < end:
        raise ValueError("Check that the event is in the future and ends after its start.")
    return marker[1], event, start, end
