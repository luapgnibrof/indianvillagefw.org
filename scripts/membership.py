"""Process self-reported IVCA contact preferences without sending mail."""
import argparse
import calendar
import imaplib
import json
import os
import re
import ssl
import sys
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from pathlib import Path

from scripts.mail_board import BOARD
from scripts.registration_book import PersonalBook, Review, ROLES

SUBJECT = "IVCA membership registration"
# IMAP modified UTF-7 encodes the literal ampersand as &-.
FOLDERS = ("INBOX", '"Residents &- Membership"')
INDEX = Path(__file__).resolve().parents[1] / "data" / "section_addresses.json"
DONE = "IVCARegDone"
REVIEW = "IVCARegReview"
LIMIT = 262144


@dataclass(frozen=True)
class Registration:
    name: str
    email: str
    address: str
    role: str


def valid_addresses():
    return {f"{n} {street}" for street, sections in json.loads(INDEX.read_text()).items()
            for numbers in sections.values() for n in numbers}


def authenticated(msg, sender):
    # Trust only the first delivery result, never a later author-supplied result.
    header = str(msg.get("Authentication-Results", "")).lower()
    server, *checks = header.split(";")
    if not re.fullmatch(r"mx\d*\.messagingengine\.com", server.strip()):
        return False
    domain = sender.rsplit("@", 1)[-1]
    return any(re.match(r"\s*dmarc=pass\b", check) and
               re.search(r"\bheader\.from=" + re.escape(domain) + r"(?=\s|$)", check)
               for check in checks)


def parse(raw, addresses):
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    if (str(msg.get("Subject", "")).strip() != SUBJECT or msg.get("In-Reply-To")
            or msg.get("Auto-Submitted", "no").lower() != "no"):
        return None
    if (len(msg.get_all("From", [])) != 1 or msg["From"].defects
            or len(msg["From"].addresses) != 1 or len(msg.get_all("To", [])) != 1
            or BOARD not in {a.addr_spec.lower() for a in msg["To"].addresses}):
        raise Review()
    sender = msg["From"].addresses[0].addr_spec.lower()
    if not authenticated(msg, sender) or len(raw) >= LIMIT:
        raise Review()
    part = msg.get_body(preferencelist=("plain",))
    if not part or part.get_filename():
        raise Review()
    lines = [s.strip() for s in part.get_content().splitlines() if s.strip()]
    if len(lines) < 6 or lines[0] != "IVCA membership request" or lines[5] != "End of request":
        raise Review()
    values = []
    for line, label in zip(lines[1:5], ("Name", "Email", "Address", "Status")):
        if not line.startswith(label + ": ") or not line.isprintable():
            raise Review()
        values.append(line.split(": ", 1)[1].strip())
    name, email, address, role = values
    if role == "Not specified":
        return None
    if (role not in ROLES or len(name) > 80 or not any(c.isalpha() for c in name)
            or email.lower() != sender or not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+", sender)
            or len(sender) > 120 or address not in addresses
            or any(s.startswith(("Status:", "IVCA membership request")) for s in lines[6:])):
        raise Review()
    return Registration(name, sender, address, role)


def checked(response):
    status, data = response
    if status != "OK":
        raise RuntimeError("IMAP operation failed")
    return data


def select(client, folder, readonly):
    checked(client.select(folder, readonly=readonly))
    if not readonly and b"\\*" not in b" ".join(client.response("PERMANENTFLAGS")[1] or []):
        raise RuntimeError("IMAP keywords unavailable")
    return client.response("UIDVALIDITY")[1][0]


def pending(client):
    # Read only exact registration candidates. Leave folder placement and read state intact.
    for folder in FOLDERS:
        validity = select(client, folder, True)
        data = checked(client.uid("search", None, "UNDELETED", "UNKEYWORD", DONE,
                                  "UNKEYWORD", REVIEW, "SUBJECT", f'"{SUBJECT}"'))
        for uid in data[0].split():
            result = checked(client.uid("fetch", uid, f"(INTERNALDATE BODY.PEEK[]<0.{LIMIT}>)"))
            if not result or not isinstance(result[0], tuple):
                continue  # The message may have been moved during the scan.
            meta, raw = result[0]
            received = calendar.timegm(imaplib.Internaldate2tuple(meta))  # TZ=UTC
            yield received, int(uid), folder, validity, raw


def process(client, book):
    addresses = valid_addresses()
    for _, uid, folder, validity, raw in sorted(pending(client)):
        if select(client, folder, False) != validity:
            raise RuntimeError("Folder changed during processing")
        try:
            reg = parse(raw, addresses)
        except (Review, ValueError, LookupError, AttributeError, TypeError):
            flags = f"({REVIEW} \\Flagged)"
        else:
            flags = f"({DONE})"
            if reg:
                try:
                    book.apply(reg)
                except Review:
                    flags = f"({REVIEW} \\Flagged)"
        checked(client.uid("store", str(uid), "+FLAGS.SILENT", flags))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    with imaplib.IMAP4_SSL("imap.fastmail.com", ssl_context=ssl.create_default_context(),
                           timeout=35) as mail:
        checked(mail.login(os.environ["FASTMAIL_USERNAME"].strip(),
                           os.environ["FASTMAIL_APP_PASSWORD"].strip()))
        for folder in FOLDERS:
            select(mail, folder, True)
        print("Verified access to both registration mail folders.")
        if not os.environ.get("FASTMAIL_CARDDAV_PASSWORD", "").strip():
            print("::warning::Set FASTMAIL_CARDDAV_PASSWORD to enable contact updates. No changes made.")
            return
        book = PersonalBook()
        book.load()
        print("Verified personal CardDAV book and both registration groups.")
        if args.apply:
            process(mail, book)
            print("Registration scan complete.")
        else:
            print("Read-only check complete. No mail or contact changes.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Public repository. Suppress exceptions containing mailbox or contact data.
        message = str(error) if type(error) is RuntimeError else type(error).__name__
        print(f"::error::Membership sync failed ({message}). Check Fastmail configuration.",
              file=sys.stderr)
        sys.exit(1)
