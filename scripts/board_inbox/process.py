"""Encrypted device drafts. Only trusted main-branch code executes."""
import json
import os
import re
import subprocess
import time
from datetime import date, datetime
from pathlib import Path

from scripts.calendar_sync import LOCAL
from scripts.waynedale import board_review as review

ROOT = "/contents/board-inbox"
REF = "?ref=ivca-board-inbox"
CODEC = Path(__file__).with_name("queue.cjs")
DONE = {"confirmed", "rejected", "expired", "withdrawn"}


def unpack(identifier, packet):
    result = subprocess.run(["node", str(CODEC), "open"], text=True,
                            input=json.dumps(dict(id=identifier, packet=packet)),
                            env={"PATH": os.environ["PATH"],
                                 "IVCA_FACEBOOK_QUEUE_KEY": os.environ["IVCA_FACEBOOK_QUEUE_KEY"]},
                            capture_output=True, timeout=10, check=True)
    return json.loads(result.stdout)


def load_file(identifier, expected=None):
    obj = review.github(f"{ROOT}/{identifier}.enc{REF}")
    if expected and obj["sha"] != expected:
        raise RuntimeError("Queue changed during processing")
    return unpack(identifier, review.decoded(obj).strip())


def make_item(identifier, blob, draft):
    day = date.fromisoformat(draft["date"])
    if day > datetime.now(LOCAL).date():
        raise ValueError("Future post")
    title, section, summary = (draft[k] for k in ("title", "category", "summary"))
    stamp = datetime.combine(day, datetime.min.time(), LOCAL).isoformat()
    fields = dict(title=title, date=stamp, author="IVCA Volunteers", categories=[section], summary=summary)
    front = "\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items())
    body = summary + "\n\n" + draft["body"].strip()
    content = f"---\n{front}\n---\n\n{body}\n"
    stem = day.isoformat() + "-" + draft["slug"]
    return dict(kind="article", board_section=section, title=title, summary=summary,
                key="fb-" + identifier, blob=blob, path="content/posts/" + stem + ".md",
                content=content, snapshot=review.digest(blob + "\n" + content),
                detail=f"{section} · {day.isoformat()} · IVCA Volunteers\n\n{body}",
                url=review.SITE + "/posts/" + stem + "/")


def verify_file(item):
    identifier = item["key"][3:]
    draft = load_file(identifier, item["blob"])
    if not draft or make_item(identifier, item["blob"], draft) != item:
        raise RuntimeError("Stale review")


def check_one(db, inbox, identifier, blob):
    key = "fb-" + identifier
    row = db.rows.get(key)
    if row and row["status"] in ("sending", "confirming"):
        raise RuntimeError("Check uncertain mail before retrying")
    if row and row["status"] in DONE:
        if row["blob"] != blob:
            raise RuntimeError("Cannot requeue a completed review")
        return
    if row and row["status"] == "submitted":
        # Publication happened already. Do not repeat the write after a slow build.
        review.confirm(db, row)
        return

    draft = load_file(identifier, blob)
    if draft is None:
        db.rows[key] = dict(status="withdrawn", blob=blob)
        db.save()
        return
    item = make_item(identifier, blob, draft)
    path = "/contents/" + item["path"]
    if not row or row["blob"] != blob:
        # Never reuse a decision for a different version or overwrite existing content.
        if review.read(path + "?ref=main"):
            raise RuntimeError("Post already exists")
        verify_file(item)
        review.request_review(db, item)
        return
    if row["snapshot"] != item["snapshot"]:
        raise RuntimeError("Rendering changed after review")
    review.check_decision(db, inbox, row)
    if row["status"] != "approved":
        return

    existing = review.read(path + "?ref=main")
    if existing:
        if review.decoded(existing) != item["content"]:
            raise RuntimeError("Conflicting post")
    else:
        if time.time() >= row["created"] + review.WEEK:
            row["status"] = "expired"
            db.save()
            return
        verify_file(item)
        review.github(path, dict(branch="main", message="Publish board-approved website update",
                                 content=review.encoded(item["content"])), method="PUT")
    row.update(status="submitted", submitted=int(time.time()),
               published={k: item[k] for k in ("kind", "board_section", "title", "summary", "url")})
    db.save()
    review.confirm(db, row)


def run(active):
    if load_file("check") != {"verified": True}:
        raise RuntimeError("Key verification failed")
    print("Device encryption and GitHub decryption verified.")
    files = review.github(ROOT + REF)
    if len(files) >= 1000:
        raise RuntimeError("Inbox needs archiving")
    items = [(obj["name"][:-4], obj["sha"]) for obj in files
             if obj["type"] == "file" and re.fullmatch("[a-f0-9]{64}[.]enc", obj["name"])]
    print("Encrypted board inbox entries:", len(items))
    if not active or not items:
        return
    db = review.Ledger()
    errors = 0
    with review.connect() as inbox:
        for identifier, blob in items:
            try:
                check_one(db, inbox, identifier, blob)
            except Exception as exc:
                print(f"::error::Board review {identifier[:10]} stopped ({type(exc).__name__}).")
                errors += 1
    if errors:
        raise SystemExit("Inspect the encrypted inbox and review states before retrying.")


if __name__ == "__main__":
    try:
        run(os.environ.get("SEND_REVIEWS") == "true")
    except Exception as exc:
        raise SystemExit(f"Encrypted inbox stopped ({type(exc).__name__}). Check branch and key.") from None
