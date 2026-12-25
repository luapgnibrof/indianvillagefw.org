"""Review individual Waynedale proposals, never merge or execute a PR."""
import base64
import json
import os
import re
import secrets
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen
from uuid import NAMESPACE_URL, uuid5

from bs4 import BeautifulSoup

from scripts.calendar_sync import LOCAL, SOURCE, build
from .approve import publish_issue
from .board_mail import WEEK, connect, deliver, digest, reply
from .review import duplicate, github, valid_source, validate

SITE = "https://indianvillagefw.org"
BOT = "github-actions[bot]"
BRANCH = "waynedale-mail-state"
LEDGER = "/contents/.github/waynedale-mail.json"


def read(path):
    try:
        return github(path)
    except HTTPError as exc:
        if exc.code != 404:
            raise


def encoded(data):
    return base64.b64encode(data.encode()).decode()


def decoded(obj):
    return base64.b64decode(obj["content"]).decode()


class Ledger:
    """Public metadata only. Use compare-and-swap before irreversible work."""
    def __init__(self):
        self.sha = None
        self.rows = {}
        if read("/git/ref/heads/" + BRANCH):
            obj = github(LEDGER + "?ref=" + BRANCH)
            self.sha = obj["sha"]
            self.rows = json.loads(decoded(obj))

    def save(self):
        args = dict(branch=BRANCH, message="Record Waynedale review progress",
                    content=encoded(json.dumps(self.rows, sort_keys=True, indent=2) + "\n"))
        if self.sha:
            args["sha"] = self.sha
        else:
            github("/git/refs", dict(ref="refs/heads/" + BRANCH,
                                     sha=github("/git/ref/heads/main")["object"]["sha"]))
        self.sha = github(LEDGER, args, method="PUT")["content"]["sha"]


def pages(path):
    for n in range(1, 101):
        rows = github(path + ("&" if "?" in path else "?") + f"per_page=100&page={n}")
        yield from rows
        if len(rows) < 100:
            return
    raise RuntimeError("Incomplete GitHub listing")


def article(number, path, raw):
    if not re.fullmatch(r"content/posts/\d{4}-\d\d-\d\d-[a-z0-9-]{1,125}\.md", path):
        raise ValueError("Unexpected path")
    if len(raw) > 10000 or not raw.startswith("---\n"):
        raise ValueError("Unexpected post")
    header, body = raw[4:].split("\n---\n", 1)
    fields = {}
    for line in header.splitlines():
        key, value = line.split(": ", 1)
        if key in fields:
            raise ValueError("Duplicate field")
        fields[key] = json.loads(value)
    if (set(fields) != {"title", "date", "author", "source", "categories", "externalUrl", "summary"}
            or fields["source"] not in ("Waynedale News", "The Waynedale News")
            or fields["author"] != "IVCA Volunteers" or fields["categories"] != ["Local News"]
            or not all(isinstance(v, str) and v.strip() and v.isprintable()
                       for k, v in fields.items() if k != "categories")):
        raise ValueError("Not a completed Waynedale draft")
    url = fields["externalUrl"]
    date = datetime.fromisoformat(fields["date"])
    if len(fields["title"]) > 180:
        raise ValueError("Invalid title")
    if (not valid_source(url) or date.tzinfo is None or date > datetime.now(LOCAL)
            or not Path(path).name.startswith(date.date().isoformat() + "-")
            or not body.strip().startswith(fields["summary"])
            or not body.strip().endswith(f"[Read the original story](<{url}>)")):
        raise ValueError("Invalid story")
    # Reconstruct the front matter from typed fields instead of trusting YAML.
    body = body.replace(f"<{url}>", url).strip()
    if (re.search(r"[<>{}\x00-\x09\x0b-\x1f]|(?:javascript|data):|^---|!\[|^\s*\[.*\]:",
                  body + "\n" + fields["title"], re.I | re.M)
            or any(not re.fullmatch(r"/(?:events|posts/[\w-]+)/|mailto:board@indianvillagefw\.org|https://(?:engage\.cityoffortwayne\.org|waynedalenews\.com)/[\w%/-]+", link)
                   for link in re.findall(r"\]\(([^)]*)\)", body))):
        raise ValueError("Unsafe markup")
    content = "---\n" + "\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}"
                                    for k, v in fields.items()) + "\n---\n\n" + body + "\n"
    return dict(kind="article", number=number, key=f"pr-{number}-" + digest(url.rstrip("/")),
                snapshot=digest(path + "\n" + raw), path=path, content=content,
                title=fields["title"], summary=fields["summary"], source=url,
                detail="Local News · " + fields["date"][:10] + "\n\n" + body,
                url=SITE + "/posts/" + Path(path).stem + "/")


def event(issue):
    if (issue["user"]["login"] != BOT or "pull_request" in issue
            or not issue["title"].startswith("[Event review] ") or issue["state"] != "open"):
        raise ValueError("Not a proposal")
    marker, data, start, end = validate(issue["body"], datetime.now(LOCAL))
    if any(t.replace(fold=1).utcoffset() != t.utcoffset() for t in (start, end)):
        raise ValueError("Ambiguous local time")
    uid = str(uuid5(NAMESPACE_URL, "waynedale-" + marker + "@indianvillagefw.org"))
    return dict(kind="event", number=issue["number"], key=f"issue-{issue['number']}",
                snapshot=digest(issue["body"].replace("\r\n", "\n")), title=data["title"],
                detail=f"{start:%A, %B %d, %Y} from {start:%I:%M %p} to {end:%I:%M %p} Fort Wayne time\n"
                       + data["location"] + "\n\n" + data["source"],
                url=SITE + "/events/#event-" + uid, data=data, uid=uid)


def proposal_files(pr):
    if (pr["user"]["login"] != BOT or pr["state"] != "open" or pr["base"]["ref"] != "main"
            or not pr["head"]["ref"].startswith("auto/local-news-")
            or pr["head"]["repo"]["full_name"] != os.environ["GITHUB_REPOSITORY"]):
        return [], False
    number = pr["number"]
    items, complete = [], True
    for f in pages(f"/pulls/{number}/files"):
        path = f["filename"]
        if path == ".github/seen-articles.json":
            continue
        if f["status"] != "added" or not re.fullmatch(r"content/posts/[a-z0-9-]+\.md", path):
            complete = False
            continue
        raw = decoded(github("/contents/" + path + "?ref=" + pr["head"]["sha"]))
        try:
            items.append(article(number, path, raw))
        except (ValueError, TypeError, KeyError):
            complete = False
            if "waynedalenews.com/" in raw:
                print(f"::warning::PR #{number} needs manual article review.")
    return items, complete


def inventory():
    for pr in pages("/pulls?state=open"):
        items, complete = proposal_files(pr)
        if items:
            yield items, complete, pr["head"]["sha"]
    for issue in pages("/issues?state=open"):
        if issue["user"]["login"] == BOT and issue["title"].startswith("[Event review] "):
            try:
                yield [event(issue)], True, None
            except (ValueError, KeyError, TypeError):
                print(f"::warning::Issue #{issue['number']} needs complete, future event details.")


def refresh(item):
    n = item["number"]
    if item["kind"] == "event":
        issue = github(f"/issues/{n}")
        if event(issue) == item:
            return issue
    elif item in proposal_files(github(f"/pulls/{n}"))[0]:
        return True
    raise RuntimeError("Changed proposal")


def calendar():
    with urlopen(SOURCE, timeout=25) as response:
        return build(response.read(), datetime.now(LOCAL))[0]


def matching(rows, item):
    data = item["data"]
    return any(r["id"] == item["uid"] and r["title"] == data["title"]
               and r["location"] == data["location"] and data["source"] in r["description"]
               and all(r[k][:16] == data["date"] + "T" + data[k] for k in ("start", "end"))
               for r in rows)


def plain(text):
    return " ".join(text.replace("’", "'").replace("“", '"').replace("”", '"').split())


def live(item):
    url = item["url"].split("#")[0]
    if not url.startswith(SITE + "/"):
        return False
    try:
        with urlopen(url, timeout=25) as response:
            if response.geturl() != url:
                return False
            page = BeautifulSoup(response.read(), "html.parser", from_encoding="utf-8")
    except HTTPError as exc:
        if exc.code == 404:
            return False
        raise
    if item["kind"] == "article":
        description = page.find("meta", attrs={"property": "og:description"})
        text = plain(page.get_text(" ", strip=True) + " " + (description.get("content", "") if description else ""))
        if "board_section" in item:
            return plain(item["title"]) in text and plain(item["summary"]) in text
        return (plain(item["title"]) in text and plain(item["summary"]) in text
                and page.find("a", href=item["source"]) is not None)
    node = page.find(id="event-" + item["uid"])
    if not node or not matching(calendar(), item):
        return False
    d = item["data"]
    start, end = (datetime.fromisoformat(d["date"] + "T" + d[k]) for k in ("start", "end"))
    text = plain(node.get_text(" ", strip=True))
    return all(plain(v) in text for v in (d["title"], d["location"], start.strftime("%B %-d, %Y"),
                                          start.strftime("%-I:%M %p"), end.strftime("%-I:%M %p")))


def request_review(db, item):
    ref = secrets.token_hex(10)
    code = secrets.token_hex(16).upper()
    created = int(time.time())
    row = dict(ref=ref, created=created, proof=digest(ref + code),
               snapshot=item["snapshot"], status="sending")
    if "board_section" in item:
        row["blob"] = item["blob"]
    trial = item["key"].startswith("test-")
    if trial:
        if item["key"] in db.rows:
            raise RuntimeError("Test already queued")
        row["test_item"] = item
    db.rows[item["key"]] = row
    db.save()
    expires = datetime.fromtimestamp(created + WEEK, LOCAL).strftime("%B %d at %I:%M %p %Z")
    target = "IVCA Community Events in Fastmail and on the website" if item["kind"] == "event" else "Local News on the website"
    intro = f"Please check the source, details and privacy of this proposed {item['kind']} for {target}."
    subject = f"IVCA Waynedale {item['kind']} review [{ref}] — {item['title']}"
    if "board_section" in item:
        subject = f"IVCA website review [{ref}] — {item['title']}"
        intro = "Please check this website draft for accuracy and privacy before publication on indianvillagefw.org."
    if trial:
        subject = "TEST — " + subject
        intro = ("This is a test of our new board email workflow through GitHub Actions and Fastmail. "
                 "This example is already live. We’ll record your test decision "
                 "without changing the website or calendar.\n\n"
                 "Reply with the APPROVE or REJECT line below to receive a test confirmation of that decision.")
    deliver(subject,
            f"""Hi board members,

{intro}

{item['title']}

{item['detail']}

Reply directly to this email with one of these lines at the very top, above any quoted text.

APPROVE {code}
REJECT {code}

The first valid reply counts. Please keep the code within the board. It expires {expires}.
""", ref)
    row["status"] = "pending"
    db.save()


def rejection_message(item, trial):
    title = item["title"]
    if item["kind"] == "event":
        label = "calendar event"
        title += " — " + item["detail"].splitlines()[0]
        outcome = "This review won’t add the event to Fastmail or the website calendar."
    elif "board_section" in item:
        label = "website draft from Facebook"
        outcome = "This draft won’t be published on the website. The original Facebook post is unchanged."
    else:
        label = "Waynedale News article"
        outcome = "This draft won’t be published in Local News on the Indian Village website."
    subject = f"IVCA rejection confirmed — {title}"
    if trial:
        subject = "TEST — " + subject
        outcome = "This was a test. The existing website and calendar entries are unchanged."
    body = (f"Hi board members,\n\nWe recorded the board’s rejection of this {label}.\n\n"
            f"{title}\n\n{outcome}\n\nNo further action is needed.")
    return subject, body


def uncertain_delivery(row):
    return row["status"] in ("sending", "confirming") or row.get("rejection_notice") == "sending"


def check_decision(db, inbox, row, item):
    if row["status"] != "pending":
        return
    answer = reply(inbox, row)
    if answer == "APPROVE":
        row["status"] = "approved"
    elif answer == "REJECT":
        # Persist the decision and claim the send together before contacting SMTP.
        # Store no rejected draft text, private email or reviewer identity here.
        row.update(status="rejected", rejection_notice="sending")
        db.save()
        subject, body = rejection_message(item, "test_item" in row)
        deliver(subject, body, "rejected-" + row["ref"])
        row["rejection_notice"] = "sent"
    elif time.time() >= row["created"] + WEEK:
        row["status"] = "expired"
    else:
        return
    db.save()


def check_test(db, inbox, row):
    # A separate namespace keeps test decisions out of both publishing paths.
    check_decision(db, inbox, row, row["test_item"])
    if row["status"] == "approved":
        row.update(status="submitted", submitted=int(time.time()), published=row["test_item"])
        db.save()


def confirm(db, row):
    if row["status"] != "submitted":
        return
    item = row["published"]
    if not live(item):
        if time.time() - row["submitted"] > 10800:
            print("::warning::Still waiting for live verification of an approved item.")
        return
    row["status"] = "confirming"
    db.save()
    extra = ""
    if item["kind"] == "event":
        extra = "It’s also on IVCA Community Events in Fastmail.\n\n" + item["detail"].split("\n\n")[0] + "\n\n"
    subject = f"IVCA published — {item['title']}"
    message = f"The board approved “{item['title']}” and it’s now live on the Indian Village website."
    if "test_item" in row:
        subject = f"TEST — IVCA {item['kind']} confirmation — {item['title']}"
        message = (f"We recorded the test approval for “{item['title']}” and verified the existing website link. "
                   "This test made no changes to the website or calendar.")
    deliver(subject,
            f"Hi board members,\n\n{message}\n\n"
            + extra + item["url"] + "\n\nThank you for reviewing it. No further action is needed.",
            "live-" + row["ref"])
    row["status"] = "confirmed"
    db.save()


def already_posted(item):
    return any(item["source"].rstrip("/") + "/" in p.read_text(encoding="utf-8")
               or ('externalUrl: "' + item["source"].rstrip("/") + '"') in p.read_text(encoding="utf-8")
               for p in Path("content/posts").glob("*.md"))


def process(db, inbox, item):
    key, n = item["key"], item["number"]
    if key.startswith("test-") or "test_item" in db.rows.get(key, {}):
        raise ValueError("Test reviews cannot publish")
    is_event = item["kind"] == "event"
    row = db.rows.get(key)
    if row and row["status"] in ("submitted", "confirmed", "confirming"):
        return row["snapshot"] == item["snapshot"]
    if row and uncertain_delivery(row):
        raise RuntimeError("Uncertain delivery")
    if not row or row["snapshot"] != item["snapshot"]:
        if is_event:
            if duplicate(item["data"], calendar()):
                return False
        elif read("/contents/" + item["path"] + "?ref=main") or already_posted(item):
            return False
        refresh(item)
        request_review(db, item)
        return False
    check_decision(db, inbox, row, item)
    if row["status"] == "rejected":
        if is_event:
            refresh(item)
            github(f"/issues/{n}", dict(state="closed", state_reason="not_planned"), method="PATCH")
        return True
    if row["status"] != "approved" or time.time() >= row["created"] + WEEK:
        return False
    current = refresh(item)
    if is_event:
        if not matching(calendar(), item):
            if not publish_issue(current, close=False):
                raise RuntimeError("Calendar write not confirmed")
    else:
        path = "/contents/" + item["path"]
        existing = read(path + "?ref=main")
        if existing:
            if decoded(existing) != item["content"]:
                raise RuntimeError("Conflicting article")
        else:
            if already_posted(item):
                raise RuntimeError("Duplicate article")
            github(path, dict(branch="main", message=f"Publish board-approved Waynedale article from #{n}",
                              content=encoded(item["content"])), method="PUT")
    row.update(status="submitted", submitted=int(time.time()),
               published={k: v for k, v in item.items() if k != "content" and (is_event or k != "detail")})
    db.save()
    return True


def run(inbox, active):
    db = Ledger()
    errors = 0
    count = 0
    for items, complete, head in inventory():
        count += len(items)
        if not active:
            continue
        for item in items:
            try:
                if not process(db, inbox, item):
                    complete = False
            except Exception as exc:
                print(f"::error::Review #{item['number']} failed ({type(exc).__name__}). Check status before retrying.")
                errors += 1
                complete = False
        if complete:
            n = items[0]["number"]
            if head:
                pr = github(f"/pulls/{n}")
                if pr["head"]["sha"] == head and pr["state"] == "open":
                    github(f"/pulls/{n}", {"state": "closed"}, method="PATCH")
            elif db.rows[items[0]["key"]]["status"] != "rejected":
                refresh(items[0])
                github(f"/issues/{n}", dict(state="closed", state_reason="completed"), method="PATCH")
    print(f"Eligible proposals checked: {count}")
    if active:
        for key, row in db.rows.items():
            if key.startswith("fb-"):
                continue  # The encrypted inbox step owns these reviews.
            if key.startswith("test-"):
                try:
                    check_test(db, inbox, row)
                except Exception as exc:
                    print(f"::error::Test reply check failed ({type(exc).__name__}).")
                    errors += 1
                    continue
            if uncertain_delivery(row):
                print("::error::Uncertain mail delivery. Check Fastmail before reconciling the ledger.")
                errors += 1
            if row["status"] == "submitted":
                try:
                    confirm(db, row)
                except Exception as exc:
                    print(f"::error::Live confirmation failed ({type(exc).__name__}).")
                    errors += 1
    if errors:
        raise SystemExit("Some reviews require attention.")


if __name__ == "__main__":
    try:
        with connect() as inbox:
            run(inbox, os.environ.get("SEND_REVIEWS") == "true")
    except Exception as exc:
        raise SystemExit(f"Waynedale review stopped ({type(exc).__name__}).") from None
