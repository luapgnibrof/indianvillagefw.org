"""Offline tests. All mail and contacts are synthetic."""
import base64
import os
import unittest
from dataclasses import replace
from email.message import EmailMessage
from unittest.mock import Mock, patch
from xml.sax.saxutils import escape

from scripts import membership as sync
from scripts.registration_book import Card, PersonalBook, Review, new_contact


SENDER = "test+join@example.org"
ADDRESS = sorted(sync.valid_addresses())[0]
REG = sync.Registration("Test Resident", SENDER, ADDRESS, "Owner")


def message(role="Owner", email=SENDER, address=ADDRESS, auth="pass"):
    msg = EmailMessage()
    msg["Subject"] = sync.SUBJECT
    msg["To"] = sync.BOARD
    msg["From"] = SENDER
    msg["Authentication-Results"] = (
        f"mx2.messagingengine.com; dkim=pass; dmarc={auth} header.from=example.org; spf=pass")
    msg.set_content(f"IVCA membership request\nName: Test Resident\nEmail: {email}\n"
                    f"Address: {address}\nStatus: {role}\nEnd of request\n\nSent from a phone")
    return msg


def group(name):
    return (f"BEGIN:VCARD\r\nVERSION:3.0\r\nUID:{name}\r\nFN:{name}\r\n"
            "X-ADDRESSBOOKSERVER-KIND:group\r\nX-ADDRESSBOOKSERVER-MEMBER:urn:uuid:other\r\n"
            "X-EXISTING:preserve\r\nEND:VCARD\r\n")


class TestBook(PersonalBook):
    def __init__(self):
        self.path = "/dav/addressbooks/user/test@example.org/Default/"
        self.db = {self.path + g + ".vcf": group(g) for g in ["Owners", "Renters", "Rentals"]}
        self.db[self.path + "other.vcf"] = new_contact(
            replace(REG, email="other@example.org", name="Another Resident"), "other")
        self.writes = []
        self.load()

    def request(self, method, path, body=None, headers=None):
        if method == "REPORT":
            responses = "".join(
                f"<response><href>{p}</href><propstat><prop>"
                f"<c:address-data>{escape(raw)}</c:address-data></prop></propstat></response>"
                for p, raw in self.db.items())
            return (f'<multistatus xmlns="DAV:" xmlns:c="urn:ietf:params:xml:ns:carddav">'
                    f'{responses}</multistatus>').encode(), None
        if method == "PUT":
            if path in self.db:
                assert headers.get("If-Match") == '"current"'
            else:
                assert headers.get("If-None-Match") == "*"
            self.db[path] = body.decode()
            self.writes.append(path)
            return b"", None
        assert method == "GET"
        return self.db[path].encode(), '"current"'


class RegistrationTests(unittest.TestCase):
    def test_personal_book_login(self):
        with patch.dict(os.environ, FASTMAIL_USERNAME="test@example.org",
                        FASTMAIL_CARDDAV_PASSWORD="synthetic"):
            book = PersonalBook()
        self.assertEqual(book.path, "/dav/addressbooks/user/test@example.org/Default/")
        self.assertEqual(base64.b64decode(book.auth.split()[1]), b"test+Default@example.org:synthetic")

    def test_missing_contact_secret_fails_without_processing_mail(self):
        with patch.dict(os.environ, FASTMAIL_USERNAME="test@example.org",
                        FASTMAIL_APP_PASSWORD="synthetic", FASTMAIL_CARDDAV_PASSWORD=""), \
                patch.object(sync.imaplib, "IMAP4_SSL") as connection, \
                patch.object(sync, "select"), patch.object(sync, "process") as process, \
                patch("sys.argv", ["membership", "--apply"]), patch("builtins.print"):
            connection.return_value.__enter__.return_value.login.return_value = ("OK", [])
            with self.assertRaisesRegex(RuntimeError, "FASTMAIL_CARDDAV_PASSWORD"):
                sync.main()
            process.assert_not_called()

    def test_requested_year_keeps_contact_import_compatible(self):
        msg = message()
        msg.set_content(msg.get_content().replace("Sent from a phone", "Requested membership year: 2027"))
        self.assertEqual(sync.parse(msg.as_bytes(), sync.valid_addresses()), REG)

    def test_signup(self):
        self.assertEqual(sync.parse(message().as_bytes(), {ADDRESS}), REG)
        r = sync.parse(message("Renter").as_bytes(), {ADDRESS})
        self.assertEqual(r, replace(REG, role="Renter"))
        self.assertIsNone(sync.parse(message("Not specified").as_bytes(), {ADDRESS}))

    def test_never_trust_body_alone(self):
        fake = message(auth="fail")
        fake["Authentication-Results"] = "mx1.messagingengine.com; dmarc=pass header.from=example.org"
        invalid = [fake, message(email="other@example.org"), message(address="0 Unknown Street"),
                   message("Rentals"), message("Renter\nStatus: Owner")]
        for msg in invalid:
            with self.assertRaises(Review):
                sync.parse(msg.as_bytes(), {ADDRESS})
        reply = message()
        reply["In-Reply-To"] = "<other@example.org>"
        self.assertIsNone(sync.parse(reply.as_bytes(), {ADDRESS}))

    def test_create_repeat_change_preserve(self):
        book = TestBook()
        before = book.db.copy()
        book.apply(REG)
        created = book.people[-1]
        self.assertIn(created.uid, book.read(book.groups["Owners"].path).members())
        self.assertEqual(len(book.writes), 2)
        book.load()
        book.apply(REG)
        book.apply(replace(REG, role=""))
        self.assertEqual(len(book.writes), 2)
        book.apply(replace(REG, role="Renter"))
        self.assertEqual(book.read(book.groups["Owners"].path).members(), {"other"})
        self.assertEqual(book.read(book.groups["Renters"].path).members(), {"other", created.uid})
        self.assertIn("X-EXISTING:preserve", book.db[book.groups["Renters"].path])
        self.assertEqual(book.db[book.path + "Rentals.vcf"], before[book.path + "Rentals.vcf"])
        self.assertEqual(book.db[created.path], created.raw)

    def test_duplicate_or_inconsistent_person(self):
        book = TestBook()
        book.apply(REG)
        for reg in [replace(REG, name="Different Person"), replace(REG, address="123 Other"),
                    replace(REG, email="another@example.org")]:
            with self.assertRaises(Review):
                book.apply(reg)
        book.people.append(book.people[-1])
        with self.assertRaises(Review):
            book.apply(REG)
        self.assertEqual(len(book.writes), 2)

    def test_folded_member_and_escaped_name(self):
        raw = group("Owners").replace("uuid:other", "uuid:ot\r\n her")
        card = Card("group", "ETag", raw)
        self.assertEqual(card.members(), {"other"})
        self.assertIsNone(card.update_member("other", True))
        self.assertNotIn("uuid:", card.update_member("other", False))
        name = "Ríos, " + "Å" * 50
        raw = new_contact(replace(REG, name=name), "abc")
        self.assertEqual(Card("x", "", raw).name, name.casefold())
        self.assertTrue(all(len(line.encode()) <= 75 for line in raw.splitlines()))

    def test_partial_failure_retries_without_duplicate(self):
        book = TestBook()
        with patch.object(book, "set_group", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                book.apply(REG)
        book.load()
        book.apply(REG)
        self.assertEqual(len(book.people), 2)

    def test_imap_processing(self):
        mail, book = Mock(), TestBook()
        mail.uid.return_value = ("OK", [])
        queue = [(i, i, "INBOX", b"123", msg.as_bytes()) for i, msg in enumerate(
            (message(), message("Not specified"), message(auth="fail")), 1)]
        with patch.object(sync, "pending", return_value=queue), patch.object(sync, "select", return_value=b"123"):
            sync.process(mail, book)
        self.assertEqual(len(book.writes), 2)
        self.assertEqual([c.args[-1] for c in mail.uid.call_args_list],
                         ["(IVCARegDone)", "(IVCARegDone)", "(IVCARegReview \\Flagged)"])

    def test_no_acknowledgement_on_service_failure(self):
        mail, book = Mock(), Mock()
        book.apply.side_effect = RuntimeError()
        with patch.object(sync, "pending", return_value=[(1, 1, "INBOX", 1, message().as_bytes())]), \
                patch.object(sync, "select", return_value=1), self.assertRaises(RuntimeError):
            sync.process(mail, book)
        mail.uid.assert_not_called()
