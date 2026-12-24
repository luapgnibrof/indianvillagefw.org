"""Deliver a prepared digest. Keep mail credentials out of calendar processing."""
import json
import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

BOARD = "board@indianvillagefw.org"


def deliver(path):
    username = os.environ.get("FASTMAIL_USERNAME")
    password = os.environ.get("FASTMAIL_APP_PASSWORD")
    if not username or not password:
        if path.exists():
            raise SystemExit("Drafts due but Fastmail credentials are missing.")
        print("::warning::Set the Fastmail repository secrets before delivery.")
        return
    if not path.exists():
        print("Nothing to send.")
        return
    subject, body = json.loads(path.read_text(encoding="utf-8"))
    message = EmailMessage()
    message["From"] = username
    message["To"] = BOARD
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP_SSL("smtp.fastmail.com", 465, context=ssl.create_default_context(), timeout=30) as smtp:
        smtp.login(username, password)
        smtp.send_message(message, from_addr=username, to_addrs=[BOARD])
    print("Board digest accepted by Fastmail.")


if __name__ == "__main__":
    deliver(Path(os.environ["RUNNER_TEMP"]) / "board-drafts.json")
