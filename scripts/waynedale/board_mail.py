"""Fastmail transport. Never log mail, recipients' replies or credentials."""
import imaplib
import os
import re
import secrets
import smtplib
import ssl
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import formatdate

from scripts.mail_board import BOARD

WEEK = 7 * 86400


def decision(raw, ref, proof, received, created):
    if not created <= received < created + WEEK:
        return
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    if (msg.get("Auto-Submitted", "no").lower() != "no"
            or str(msg.get("In-Reply-To", "")).strip() != message_id(ref)
            or f"[{ref}]" not in str(msg.get("Subject", ""))):
        return
    part = msg.get_body(preferencelist=("plain",))
    if part and not part.get_filename():
        line = part.get_content().lstrip().partition("\n")[0].strip()
        m = re.fullmatch(r"(APPROVE|REJECT) ([0-9A-F]{32})", line.upper())
        if m and secrets.compare_digest(proof, digest(ref + m[2])):
            return m[1]


def digest(value):
    import hashlib
    return hashlib.sha256(value.encode()).hexdigest()


def message_id(ref):
    return f"<ivca-{ref}@indianvillagefw.org>"


def connect():
    user = os.environ["FASTMAIL_USERNAME"].strip()
    password = os.environ["FASTMAIL_APP_PASSWORD"].strip()
    if not user or not password:
        raise SystemExit("Missing Fastmail mail secrets.")
    client = imaplib.IMAP4_SSL("imap.fastmail.com", 993, ssl_context=ssl.create_default_context(), timeout=25)
    try:
        client.login(user, password)
        if client.select("INBOX", readonly=True)[0] != "OK":
            raise RuntimeError()
    except Exception:
        raise SystemExit("Fastmail inbox check failed. Check IMAP permission and login.") from None
    print("Fastmail read-only inbox access verified.")
    return client


def deliver(subject=None, body=None, ref=None):
    user = os.environ["FASTMAIL_USERNAME"].strip()
    with smtplib.SMTP_SSL("smtp.fastmail.com", 465, context=ssl.create_default_context(), timeout=25) as smtp:
        smtp.login(user, os.environ["FASTMAIL_APP_PASSWORD"].strip())
        if subject is None:
            print("Fastmail SMTP login verified. No mail sent.")
            return
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Reply-To"] = user, BOARD, user
        msg["Subject"], msg["Date"] = subject, formatdate(localtime=False)
        msg["Message-ID"] = message_id(ref)
        msg.set_content(body)
        smtp.send_message(msg, from_addr=user, to_addrs=[BOARD])


def reply(client, record):
    import calendar
    ref = record["ref"]
    status, data = client.uid("search", None, "HEADER", "Subject", ref)
    if status != "OK":
        raise RuntimeError("IMAP search failed")
    # Ascending UID order, using the server's date rather than the sender's Date.
    for uid in sorted(data[0].split(), key=int):
        status, parts = client.uid("fetch", uid, "(INTERNALDATE BODY.PEEK[]<0.262144>)")
        if status != "OK" or not isinstance(parts[0], tuple):
            raise RuntimeError("IMAP read failed")
        meta, raw = parts[0]
        received = calendar.timegm(imaplib.Internaldate2tuple(meta))  # workflow uses TZ=UTC
        try:
            answer = decision(raw, ref, record["proof"], received, record["created"])
        except (ValueError, LookupError, TypeError):
            continue
        if answer:
            return answer


if __name__ == "__main__":
    with connect():
        try:
            deliver()
        except Exception:
            raise SystemExit("Fastmail SMTP login failed.") from None
