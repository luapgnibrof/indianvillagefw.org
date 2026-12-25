import json
import unittest
from email.message import EmailMessage
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from scripts.waynedale import board_mail as mail, board_review as board
from scripts.waynedale.review import review_body

URL = "https://waynedalenews.com/2026/12/community-event/"
DATA = dict(title="Park cleanup", date="2090-06-02", start="09:00", end="12:00",
            source=URL, location="Indian Village")
ISSUE = dict(number=20, state="open", user=dict(login=board.BOT),
             title="[Event review] Park cleanup", body=review_body(DATA))
PATH = "content/posts/2020-01-02-neighborhood.md"
FIELDS = dict(title="Neighborhood day", date="2020-01-02T08:00:00-05:00", author="IVCA Volunteers",
              source="Waynedale News", categories=["Local News"], externalUrl=URL, summary="A community project.")
RAW = "---\n" + "\n".join(f"{k}: {json.dumps(v)}" for k, v in FIELDS.items()) + "\n---\n\n" + FIELDS["summary"] + "\n\n[Read the original story](<" + URL + ">)\n"


def message(code, ref="abcdef", verb="APPROVE", auto="no"):
    msg = EmailMessage()
    msg["In-Reply-To"] = mail.message_id(ref)
    msg["Subject"] = f"Re: A proposal [{ref}]"
    msg["Auto-Submitted"] = auto
    msg.set_content(verb + " " + code + "\n\n> quoted line")
    return msg.as_bytes()


class Review(unittest.TestCase):
    def setUp(self):
        self.db = SimpleNamespace(rows={}, save=MagicMock())
        self.event = board.event(ISSUE)
        self.post = board.article(10, PATH, RAW)

    def test_valid_and_invalid(self):
        code = "C" * 32
        def check(raw, received=101):
            return mail.decision(raw, "abcdef", mail.digest("abcdef" + code), received, 100)
        self.assertEqual(check(message(code)), "APPROVE")
        self.assertEqual(check(message(code, verb="REJECT")), "REJECT")
        self.assertFalse(check(message(code), 99))
        self.assertFalse(check(message(code), 100 + mail.WEEK))
        self.assertFalse(check(message(code, auto="auto-replied")))
        self.assertFalse(check(message(code, ref="different")))
        self.assertFalse(check(message("D" * 32)))
        self.assertFalse(check(message(code, verb="> APPROVE")))

    def test_first_reply(self):
        client = MagicMock()
        code = "A" * 32
        meta = b'1 (INTERNALDATE "25-Dec-2026 00:00:00 +0000" BODY[]'
        client.uid.side_effect = [("OK", [b"20 19"]), ("OK", [(meta, message(code, verb="REJECT"))])]
        row = dict(ref="abcdef", created=1798156800, proof=mail.digest("abcdef" + code))
        self.assertEqual(mail.reply(client, row), "REJECT")
        self.assertEqual(client.uid.call_args.args[1], b"19")

    def test_block_drafts_and_unsafe_markup(self):
        for raw in (RAW.replace("summary:", "draft: true\nsummary:"), RAW + "<script>",
                    RAW.replace("A community", "{{< foo >}} community"),
                    RAW.replace("A community", "[x](javascript:alert) community")):
            with self.assertRaises(ValueError):
                board.article(10, PATH, raw)

    @patch.object(board, "deliver")
    @patch.object(board, "refresh")
    @patch.object(board, "calendar", return_value=[])
    @patch.object(board, "reply", return_value=None)
    def test_revision_and_no_resend(self, reply, calendar, refresh, deliver):
        board.process(self.db, None, self.event)
        first = self.db.rows[self.event["key"]]
        code = deliver.call_args.args[1].split("APPROVE ")[1].split()[0]
        self.assertNotIn(code, json.dumps(self.db.rows))
        board.process(self.db, None, self.event)
        deliver.assert_called_once()
        reply.return_value = "APPROVE"
        revised = board.event(dict(ISSUE, body=ISSUE["body"].replace("Indian Village", "City Park")))
        board.process(self.db, None, revised)
        self.assertNotEqual(first["ref"], self.db.rows[revised["key"]]["ref"])
        self.assertEqual(deliver.call_count, 2)
        reply.assert_called_once()

    @patch.object(board, "deliver", side_effect=TimeoutError)
    def test_uncertain_delivery(self, deliver):
        with self.assertRaises(TimeoutError):
            board.request_review(self.db, self.post)
        with self.assertRaises(RuntimeError):
            board.process(self.db, None, self.post)
        deliver.assert_called_once()

    @patch.object(board, "refresh", return_value=ISSUE)
    @patch.object(board, "calendar", return_value=[])
    @patch.object(board, "publish_issue", return_value=True)
    @patch.object(board, "reply", return_value="APPROVE")
    @patch.object(board, "live", side_effect=[False, True])
    @patch.object(board, "deliver")
    def test_event_and_confirmation(self, deliver, live, reply, publish, calendar, refresh):
        board.request_review(self.db, self.event)
        self.assertTrue(board.process(self.db, None, self.event))
        self.assertTrue(board.process(self.db, None, self.event))
        publish.assert_called_once_with(ISSUE, close=False)
        row = self.db.rows[self.event["key"]]
        board.confirm(self.db, row)
        deliver.assert_called_once()
        board.confirm(self.db, row)
        self.assertEqual(row["status"], "confirmed")
        self.assertIn(self.event["url"], deliver.call_args.args[1])

    @patch.object(board, "refresh")
    @patch.object(board, "reply", return_value="APPROVE")
    @patch.object(board, "read", return_value=None)
    @patch.object(board, "already_posted", return_value=False)
    @patch.object(board, "github")
    @patch.object(board, "deliver")
    def test_article_only(self, deliver, github, posted, read, reply, refresh):
        board.request_review(self.db, self.post)
        board.process(self.db, None, self.post)
        github.assert_called_once()
        self.assertEqual(github.call_args.args[0], "/contents/" + PATH)
        self.assertEqual(board.decoded(github.call_args.args[1]), self.post["content"])

    @patch.object(board, "refresh")
    @patch.object(board, "reply", return_value="REJECT")
    @patch.object(board, "publish_issue")
    @patch.object(board, "github")
    @patch.object(board, "deliver")
    def test_rejection(self, deliver, github, publish, reply, refresh):
        board.request_review(self.db, self.event)
        board.process(self.db, None, self.event)
        publish.assert_not_called()
        self.assertEqual(github.call_args.args[1]["state_reason"], "not_planned")
        self.assertEqual(deliver.call_count, 2)
        subject, body, msg_id = deliver.call_args.args
        self.assertIn("rejection confirmed", subject)
        self.assertIn(self.event["title"], subject)
        self.assertIn(self.event["detail"].splitlines()[0], body)
        self.assertIn("Fastmail or the website calendar", body)
        self.assertEqual(msg_id, "rejected-" + self.db.rows[self.event["key"]]["ref"])

    @patch.object(board, "read", return_value=None)
    @patch.object(board, "github")
    def test_ledger(self, github, read):
        github.side_effect = [dict(object=dict(sha="main")), {}, dict(content=dict(sha="one")),
                              dict(content=dict(sha="two"))]
        db = board.Ledger()
        db.rows["pr-1"] = dict(status="pending")
        db.save()
        self.assertEqual(db.sha, "one")
        db.save()
        args = github.call_args.args[1]
        self.assertEqual(args["sha"], "one")
        self.assertEqual(args["branch"], board.BRANCH)
        self.assertEqual(json.loads(board.decoded(args)), db.rows)

    @patch.object(board, "urlopen")
    def test_article_page(self, fetch):
        response = fetch.return_value.__enter__.return_value
        response.geturl.return_value = self.post["url"]
        response.read.return_value = b"<html>Not the article</html>"
        self.assertFalse(board.live(self.post))
        response.read.return_value = (f'<h1>Neighborhood day</h1><p>A community project.</p><a href="{URL}">Source</a>').encode()
        self.assertTrue(board.live(self.post))

    @patch.object(board, "github")
    @patch.object(board, "publish_issue")
    @patch.object(board, "inventory", return_value=[])
    @patch.object(board, "live", return_value=True)
    @patch.object(board, "deliver")
    def test_trial_pair(self, deliver, live, inventory, publish, github):
        for item in (self.post, self.event):
            item["key"] = "test-" + item["kind"]
            board.request_review(self.db, item)
            subject, text, ref = deliver.call_args.args
            self.assertTrue(subject.startswith("TEST"))
            self.assertIn(item["title"], text)
            code = text.split("\nAPPROVE ")[1].split()[0]
            row = self.db.rows[item["key"]]
            self.assertNotIn(code, json.dumps(row))
            self.assertEqual(mail.decision(message(code, ref), ref, row["proof"],
                                           row["created"], row["created"]), "APPROVE")
            with self.assertRaises(RuntimeError):
                board.request_review(self.db, item)
            with self.assertRaises(ValueError):
                board.process(self.db, None, item)
        self.assertEqual(deliver.call_count, 2)
        with patch.object(board, "Ledger", return_value=self.db), patch.object(
                board, "reply", return_value="APPROVE"):
            board.run(None, True)
            board.run(None, True)
        self.assertEqual(deliver.call_count, 4)
        for item, call in zip((self.post, self.event), deliver.call_args_list[2:]):
            self.assertTrue(call.args[0].startswith("TEST"))
            self.assertIn(item["url"], call.args[1])
            self.assertEqual(self.db.rows[item["key"]]["status"], "confirmed")
        publish.assert_not_called()
        github.assert_not_called()

    @patch.object(board, "deliver")
    def test_trial_rejection(self, deliver):
        self.event["key"] = "test-event"
        board.request_review(self.db, self.event)
        row = self.db.rows["test-event"]
        with patch.object(board, "reply", return_value="REJECT"):
            board.check_test(self.db, None, row)
        self.assertEqual(row["status"], "rejected")
        board.check_test(self.db, None, row)
        board.confirm(self.db, row)
        self.assertEqual(deliver.call_count, 2)
        self.assertTrue(deliver.call_args.args[0].startswith("TEST"))
        self.assertIn("This was a test", deliver.call_args.args[1])

    @patch.object(board, "github")
    @patch.object(board, "deliver")
    def test_article_rejection_from_reply(self, deliver, github):
        board.request_review(self.db, self.post)
        row = self.db.rows[self.post["key"]]
        code = deliver.call_args.args[1].split("\nREJECT ")[1].split()[0]
        decision = mail.decision(message(code, row["ref"], "REJECT"), row["ref"],
                                 row["proof"], row["created"], row["created"])
        with patch.object(board, "reply", return_value=decision) as reply:
            self.assertTrue(board.process(self.db, None, self.post))
            self.assertTrue(board.process(self.db, None, self.post))
            reply.assert_called_once()
        self.assertEqual(row["status"], "rejected")
        self.assertEqual(row["rejection_notice"], "sent")
        self.assertEqual(deliver.call_count, 2)
        subject, body, mid = deliver.call_args.args
        self.assertIn(self.post["title"], subject)
        self.assertIn("Waynedale News article", body)
        self.assertNotIn(code, subject + body + mid)
        self.assertNotIn(self.post["url"], body)
        github.assert_not_called()

    @patch.object(board, "deliver")
    @patch.object(board, "reply", return_value="REJECT")
    def test_rejection_timeout_no_resend(self, reply, deliver):
        board.request_review(self.db, self.post)
        row = self.db.rows[self.post["key"]]
        def timeout(*args):
            self.assertEqual(row["status"], "rejected")
            self.assertEqual(row["rejection_notice"], "sending")
            self.db.save.assert_called_once()
            raise TimeoutError()
        self.db.save.reset_mock()
        deliver.side_effect = timeout
        with self.assertRaises(TimeoutError):
            board.process(self.db, None, self.post)
        with self.assertRaises(RuntimeError):
            board.process(self.db, None, self.post)
        self.assertEqual(deliver.call_count, 2)

    @patch.object(board, "deliver")
    def test_no_backfill_or_expiry_notice(self, deliver):
        row = dict(status="rejected", snapshot=self.post["snapshot"])
        self.db.rows[self.post["key"]] = row
        self.assertTrue(board.process(self.db, None, self.post))
        row.update(status="pending", created=0)
        with patch.object(board, "reply", return_value=None):
            self.assertFalse(board.process(self.db, None, self.post))
        self.assertEqual(row["status"], "expired")
        deliver.assert_not_called()
