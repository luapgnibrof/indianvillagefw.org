"""Isolated, one-run IVCA membership integration check. No SMTP or inbox processing."""
import http.client
import imaplib
import os
import ssl
import sys
import time
import uuid
from contextlib import contextmanager
from email.message import EmailMessage
from email.policy import SMTP
from unittest.mock import patch

from scripts import membership as sync
from scripts.registration_book import Card, ElementTree, HOST, PersonalBook, normalized, street

# Captured from the published form with the test identity replaced at runtime.
TEMPLATE = """IVCA membership request
Name: {name}
Email: {email}
Address: 2203 Indian Village Blvd
Status: {role}
End of request"""
SUBJECT = "IVCA membership registration"
ID = uuid.uuid4().hex
NAME = "IVCA Registration Test " + ID[:10]
EMAIL = f"ivca-{ID}@example.invalid"
ADDRESS = "2203 Indian Village Blvd"
FOLDER = "IVCA-Registration-Test-" + ID
ROLES = {"Owner": "Owners", "Renter": "Renters"}
BLANK = "Not specified"


def require(condition, explanation):
    if not condition:
        raise RuntimeError(explanation)


def fixture(role):
    msg = EmailMessage(policy=SMTP)
    msg["Subject"] = SUBJECT
    msg["To"] = sync.BOARD
    msg["From"] = EMAIL
    msg["X-IVCA-Test"] = ID
    msg["Message-ID"] = f"<{uuid.uuid4().hex}@example.invalid>"
    msg.set_content(TEMPLATE.format(name=NAME, email=EMAIL, role=role))
    return msg.as_bytes()


@contextmanager
def mailbox(mail):
    # A new random folder only. Never apply mail operations to a resident folder.
    sync.checked(mail.create(FOLDER))
    validity = sync.select(mail, FOLDER, True)
    try:
        with patch.object(sync, "FOLDERS", (FOLDER,)):
            yield
    finally:
        require(sync.select(mail, FOLDER, True) == validity, "Scratch folder changed")
        all_ids = sync.checked(mail.uid("search", None, "ALL"))
        owned = sync.checked(mail.uid("search", None, "HEADER", "X-IVCA-Test", ID))
        require(owned == all_ids, "Unexpected message in scratch folder")
        sync.checked(mail.unselect())
        sync.checked(mail.delete(FOLDER))
        require(not any(sync.checked(mail.list('""', FOLDER))), "Scratch folder still listed")
        print("PASS Temporary mail folder removed")


class CheckBook(PersonalBook):
    created = None

    def request(self, method, path, body=None, headers=None):
        if method == "PUT":
            self.guard(path, body.decode(), headers)
        response = super().request(method, path, body, headers)
        if method == "REPORT":
            tree = ElementTree.fromstring(response[0])
            self.rosters = {}
            for item in tree.findall("{DAV:}response"):
                data = item.findtext(".//{urn:ietf:params:xml:ns:carddav}address-data")
                if data:
                    card = Card("", "", data)
                    if card.kind == "group":
                        self.rosters[item.findtext("{DAV:}href")] = card.members()
        return response

    def guard(self, path, raw, headers):
        # Only permit creation of this random test card, or changing its own membership.
        new = Card(path, "", raw)
        if new.kind == "individual":
            require(self.created is None and headers.get("If-None-Match") == "*"
                    and path == self.path + new.uid + ".vcf" and self.mine(new)
                    and path not in self.original and new.uid not in self.original_uids,
                    "Refused unrelated contact write")
            self.created = (path, new.uid)
        else:
            require(new.kind == "group" and self.created and headers.get("If-Match")
                    and path in {c.path for c in self.groups.values()}, "Refused unrelated group write")
            old = self.read(path)
            require(old.kind == "group" and new.name == old.name and new.uid == old.uid
                    and old.members() ^ new.members() == {self.created[1]},
                    "Unexpected change to a group")

    @staticmethod
    def mine(card):
        return (card.kind == "individual" and card.name == normalized(NAME)
                and card.emails == {EMAIL} and card.addresses == {street(ADDRESS)})

    def start(self):
        self.load()
        require(ROLES == sync.ROLES, "Unexpected registration mapping")
        require(not any(EMAIL in c.emails or c.name == normalized(NAME) for c in self.people),
                "Test identity collision")
        self.original = {c.path: c.raw for c in self.people}
        self.original_uids = {v for c in self.people for v in c.values("UID")}
        self.original_rosters = self.rosters
        self.original_roles = {key: c.members() for key, c in self.groups.items()}

    def verify(self, expected):
        self.load()
        uid = self.created[1] if self.created else None
        rest = {c.path: c.raw for c in self.people if EMAIL not in c.emails}
        require(rest == self.original, "Existing contact data changed during test")
        found = [c for c in self.people if EMAIL in c.emails]
        if expected:
            require(len(found) == 1 and self.mine(found[0]) and found[0].uid == uid,
                    "Test contact missing, changed or duplicated")
        else:
            require(not found, "Unexpected test contact")
        for key, group in self.groups.items():
            wanted = self.original_roles[key] | ({uid} if key == expected else set())
            require(group.members() == wanted, "Role membership mismatch")
        require({path: ids - {uid} for path, ids in self.rosters.items()} == self.original_rosters
                and sum(uid in ids for ids in self.rosters.values()) == int(bool(expected)),
                "Unexpected group membership")

    def cleanup(self):
        if self.created:
            path, uid = self.created
            self.load()
            if any(EMAIL in c.emails for c in self.people):
                check = self.read(path)
                require(self.mine(check) and check.uid == uid, "Unrecognized test card")
                for group in ROLES.values():
                    self.set_group(group, uid, False)
                card = self.read(path)
                require(self.mine(card) and card.uid == uid and card.etag
                        and path == self.path + uid + ".vcf" and path not in self.original,
                        "Refused unrelated cleanup")
                conn = http.client.HTTPSConnection(HOST, timeout=35)
                try:
                    conn.request("DELETE", path, headers={"Authorization": self.auth, "If-Match": card.etag})
                    require(conn.getresponse().status in (200, 204), "Test card cleanup failed")
                finally:
                    conn.close()
        self.verify(None)
        print("PASS No test card remains, existing people and all group memberships match baseline")


class MemoryBook:
    """Exercise live IMAP even when CardDAV has not been configured."""
    def start(self):
        from scripts.test_registration import TestBook
        self.book = TestBook()
        self.apply = self.book.apply
        print("Testing real Fastmail IMAP with simulated contact writes only")

    def verify(self, expected):
        self.book.load()
        cards = [card for card in self.book.people if EMAIL in card.emails]
        require(len(cards) == int(bool(expected)), "Simulated contact count mismatch")
        if cards:
            groups = {k for k, g in self.book.groups.items() if cards[0].uid in g.members()}
            require(groups == {expected}, "Simulated group mismatch")

    def cleanup(self):
        pass


def exercise(mail, book):
    book.start()
    if isinstance(book, CheckBook):
        print("PASS Loaded live CardDAV contacts and both private role groups")
    try:
        for role, expected in [(BLANK, None), ("Owner", "Owners"), ("Owner", "Owners"),
                               ("Renter", "Renters"), (BLANK, "Renters"), ("Owner", "Owners")]:
            raw = fixture(role)
            sync.checked(mail.append(FOLDER, None, None, raw))
            for delay in (0, 1, 2, 4, 8, 12):
                if delay:
                    time.sleep(delay)
                queue = list(sync.pending(mail))
                if queue:
                    break
            require(len(queue) == 1, "Scratch registration search returned " + str(len(queue)))
            if delay:
                print("PASS Newly appended test registration appeared after a retry")
            date, number, folder, validity, received = queue[0]
            require(folder == FOLDER and received == raw, "Unexpected registration payload")
            # Model a successful delivery in memory only. No email is sent or vouched for.
            header = b"Authentication-Results: mx2.messagingengine.com; dmarc=pass header.from=example.invalid\r\n"
            with patch.object(sync, "pending", return_value=[(date, number, folder, validity, header + received)]):
                sync.process(mail, book)
            done = sync.checked(mail.uid("search", None, "UID", str(number), "KEYWORD", sync.DONE))
            require(done[0].split() == [str(number).encode()] and not list(sync.pending(mail)),
                    "Registration not marked complete")
            book.verify(expected)
            print("PASS", role, "->", expected or "no card",
                  "verified from a fresh server read" if isinstance(book, CheckBook)
                  else "verified with real IMAP and simulated CardDAV")
    finally:
        book.cleanup()


def main():
    with imaplib.IMAP4_SSL("imap.fastmail.com", ssl_context=ssl.create_default_context(),
                           timeout=35) as mail:
        sync.checked(mail.login(os.environ["FASTMAIL_USERNAME"].strip(),
                                os.environ["FASTMAIL_APP_PASSWORD"].strip()))
        with mailbox(mail):
            exercise(mail, MemoryBook() if "--mail-only" in sys.argv else CheckBook())


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # No raw responses or personal data in the public Actions log.
        error = str(exc) if type(exc) is RuntimeError else type(exc).__name__
        print("::error::Registration test failed (" + error + ")")
        sys.exit(1)
