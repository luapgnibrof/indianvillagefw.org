"""Private Fastmail index for ongoing records inquiries. Never log mailbox data."""
import base64
import hashlib
import http.client
import imaplib
import json
import os
import re
import ssl
import sys
from datetime import date, datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
from urllib.parse import quote

ROOT = "/IVCA Private Operations/"
CONFIG = "Watch-settings.json"
INDEX = "Reply-check.json"
LIMIT = 2_000_000


def files(method, name, data=b"", headers=None):
    if (name not in (CONFIG, INDEX, "Postal-verified.json", "Postal-original.json", "Postal-state.json", "IVCA-USPS-remaining.html")
            and not re.fullmatch(r"ZIP-[0-9]{8}T[0-9]{6}Z-[0-9]+-(before|after)\.vcf", name)):
        raise ValueError()
    if method not in ("GET", "PUT") or (method == "PUT" and name in (CONFIG, "Postal-original.json", "Postal-verified.json")):
        raise ValueError()
    login = os.environ["FASTMAIL_USERNAME"].strip()
    password = os.environ["FASTMAIL_FILES_PASSWORD"].strip()
    if not login or not password:
        raise ValueError()
    auth = base64.b64encode(f"{login}:{password}".encode()).decode()
    conn = http.client.HTTPSConnection("myfiles.fastmail.com", context=ssl.create_default_context(), timeout=30)
    try:
        conn.request(method, quote(ROOT + name), data, {"Authorization": "Basic " + auth, **(headers or {})})
        response = conn.getresponse()
        payload = response.read(LIMIT + 1)
        if len(payload) > LIMIT:
            raise ValueError()
        return response.status, payload, response.getheader("ETag")
    finally:
        conn.close()


def read(name):
    code, data, tag = files("GET", name)
    if code == 404:
        return None, None
    if code != 200 or not tag or tag.startswith("W/"):
        raise ValueError()
    return json.loads(data), tag


def save(index, old_tag):
    data = (json.dumps(index, indent=2, ensure_ascii=False) + "\n").encode()
    if len(data) > LIMIT:
        raise ValueError()
    guard = {"If-Match": old_tag} if old_tag else {"If-None-Match": "*"}
    code, _, _ = files("PUT", INDEX, data, {"Content-Type": "application/json", **guard})
    if code not in (200, 201, 204) or read(INDEX)[0] != index:
        raise ValueError()


def checked(result):
    code, rows = result
    if code != "OK":
        raise ValueError()
    return rows


def quoted(value):
    if not value.isascii() or re.search(r'[\x00-\x1f\x7f]', value) or len(value) > 200:
        raise ValueError()
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


def folders(mail):
    # IMAP LIST returns modified UTF-7 mailbox names. Preserve quoting.
    for row in checked(mail.list()):
        match = re.fullmatch(rb'\(([^)]*)\) (?:NIL|"[^"]*") (.+)', row)
        if not match:
            raise ValueError()
        flags, box = match.groups()
        if set(flags.lower().split()) & {b'\\noselect', b'\\drafts', b'\\sent', b'\\all'}:
            continue
        if box.strip(b'"').lower() in (b"sent", b"sent items", b"drafts"):
            continue
        yield box


def header(mail, uid):
    result = checked(mail.uid("fetch", uid, "(BODY.PEEK[HEADER.FIELDS (FROM DATE SUBJECT MESSAGE-ID)])"))
    record = next((x[1] for x in result if isinstance(x, tuple)), None)
    if not record:
        raise ValueError()
    msg = BytesParser(policy=policy.default).parsebytes(record, headersonly=True)
    identity = str(msg.get("Message-ID", "")).strip().encode() or record
    key = hashlib.sha256(identity).hexdigest()
    sender = parseaddr(str(msg.get("From", "")))[1].lower()
    return key, sender, {"sent": str(msg.get("Date", ""))[:100], "sender": sender[:255],
                         "subject": " ".join(str(msg.get("Subject", "")).split())[:300]}


def collect(mail, watches, index, login):
    # Only search for the privately configured inquiries. Never download bodies or attachments.
    found_inbox = False
    for box in folders(mail):
        info = checked(mail.select(box, readonly=True))
        found_inbox |= box.strip(b'"').upper() == b"INBOX"
        if not int(info[0]):
            continue
        for label, spec in watches.items():
            start = date.fromisoformat(spec["since"]).strftime("%d-%b-%Y")
            terms = [("FROM", a) for a in spec["senders"]] + [("TEXT", t) for t in spec["phrases"]]
            if not 1 <= len(terms) <= 20:
                raise ValueError()
            args = ["OR"] * (len(terms) - 1)
            for field, value in terms:
                args.extend([field, quoted(value)])
            uids = checked(mail.uid("search", None, "UNDELETED", "SINCE", start, *args))[0].split()
            for uid in uids:
                key, sender, details = header(mail, uid)
                if sender == login.lower() or sender.endswith("@indianvillagefw.org"):
                    continue
                index["candidates"].setdefault(label, {}).setdefault(key, details)
    if not found_inbox:
        raise ValueError()


def main():
    print("Checking private settings and index.")
    settings, tag = read(CONFIG)
    if settings is None or settings.get("version") != 1:
        raise ValueError()
    watches = {k: v for k, v in settings["watches"].items() if v["enabled"] is True}
    if not watches:
        return
    index, old_tag = read(INDEX)
    if index is None:
        index = {"version": 1, "candidates": {}}
    if index.get("version") != 1:
        raise ValueError()
    print("Checking the read-only mail connection.")
    username = os.environ["FASTMAIL_USERNAME"].strip()
    with imaplib.IMAP4_SSL("imap.fastmail.com", ssl_context=ssl.create_default_context(), timeout=35) as mail:
        checked(mail.login(username, os.environ["FASTMAIL_APP_PASSWORD"].strip()))
        print("Checking configured mail folders.")
        collect(mail, watches, index, username)
    if read(CONFIG)[1] != tag:
        raise ValueError()
    index["checked_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    index["active"] = sorted(watches)
    print("Verifying the private index.")
    save(index, old_tag)
    print("Read-only mail scan and private index verification passed.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Repository and Actions logs are public. Never log provider errors or results.
        print(f"::error::Private monitor failed ({type(error).__name__}). Review the connection and settings.")
        sys.exit(1)
