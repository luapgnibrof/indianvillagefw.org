import base64
import json
import os
import secrets
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from scripts.board_inbox import process as queue

review = queue.review
DRAFT = dict(title="New neighborhood map", category="Board Updates", date="2026-01-02",
             slug="neighborhood-map", summary="A revised map is available.",
             body="Find the map on [our website](/map/).")
ID = "a" * 64


class Transport(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = home.name
        folder = Path(self.home) / ".local/share/ivca-review"
        folder.mkdir(parents=True)
        key = secrets.token_hex(32)
        (folder / "IVCA_FACEBOOK_QUEUE_KEY.txt").write_text(key)
        env = patch.dict(os.environ, IVCA_FACEBOOK_QUEUE_KEY=key)
        env.start()
        self.addCleanup(env.stop)

    def device(self, mode, **kwargs):
        payload = dict(source="fbexample123", **kwargs)
        result = subprocess.run(["node", str(queue.CODEC), mode], text=True,
                                input=json.dumps(payload), capture_output=True, check=True,
                                env=dict(HOME=self.home, PATH=os.environ["PATH"]))
        return json.loads(result.stdout)

    def test_round_trip(self):
        sample = self.device("probe")
        self.assertEqual(queue.unpack(sample["id"], sample["packet"]), {"verified": True})
        item = self.device("seal", draft=DRAFT)
        again = self.device("seal", draft=DRAFT)
        self.assertEqual(item["id"], again["id"])
        self.assertNotEqual(item["packet"], again["packet"])
        self.assertEqual(queue.unpack(item["id"], item["packet"]), DRAFT)
        self.assertTrue(self.device("seal", draft=DRAFT, previous=item["packet"])["unchanged"])
        self.assertIsNone(queue.unpack(item["id"], self.device("withdraw")["packet"]))
        self.assertNotIn(DRAFT["title"], json.dumps(item))
        self.assertNotIn("fbexample123", json.dumps(item))

    def test_mismatch(self):
        item = self.device("seal", draft=DRAFT)
        bad = bytearray(base64.b64decode(item["packet"]))
        bad[-1] ^= 1
        for identifier, packet in [(ID, item["packet"]), (item["id"], base64.b64encode(bad).decode())]:
            with self.assertRaises(subprocess.CalledProcessError):
                queue.unpack(identifier, packet)
        with patch.dict(os.environ, IVCA_FACEBOOK_QUEUE_KEY=secrets.token_hex(32)):
            with self.assertRaises(subprocess.CalledProcessError):
                queue.unpack(item["id"], item["packet"])

    def test_private_or_unsafe(self):
        for draft in (dict(DRAFT, body="https://www.facebook.com/groups/123/"),
                      dict(DRAFT, source="private"), dict(DRAFT, title="Hi\nBcc: x"),
                      dict(DRAFT, slug="../bad"), dict(DRAFT, body="{{< test >}}"),
                      dict(DRAFT, category="Local News")):
            with self.assertRaises(subprocess.CalledProcessError):
                self.device("seal", draft=draft)


class Reviews(unittest.TestCase):
    def setUp(self):
        self.db = SimpleNamespace(rows={}, save=MagicMock())
        self.key = "fb-" + ID
        for module, attr, value in [(queue, "load_file", DRAFT), (review, "read", None),
                                    (review, "github", None), (review, "reply", None),
                                    (review, "deliver", None), (review, "live", False)]:
            p = patch.object(module, attr, return_value=value)
            setattr(self, attr, p.start())
            self.addCleanup(p.stop)

    def step(self, blob="v1"):
        queue.check_one(self.db, None, ID, blob)
        return self.db.rows[self.key]

    def test_publication_and_verification(self):
        row = self.step()
        self.assertEqual(row["status"], "pending")
        self.assertNotIn(DRAFT["title"], json.dumps(row))
        self.assertNotIn("Waynedale", self.deliver.call_args.args[0])
        self.assertIn(DRAFT["body"], self.deliver.call_args.args[1])
        self.step()
        self.deliver.assert_called_once()
        self.github.assert_not_called()
        self.reply.return_value = "APPROVE"
        self.step()
        self.github.assert_called_once()
        path, args = self.github.call_args.args
        self.assertEqual(path, "/contents/content/posts/2026-01-02-neighborhood-map.md")
        self.assertEqual(args["branch"], "main")
        self.assertIn(DRAFT["body"], review.decoded(args))
        self.assertEqual(row["status"], "submitted")
        self.deliver.assert_called_once()
        self.live.return_value = True
        self.step()
        self.step()
        self.github.assert_called_once()
        self.assertEqual(self.deliver.call_count, 2)
        self.assertIn("https://indianvillagefw.org/posts/2026-01-02-neighborhood-map/",
                      self.deliver.call_args.args[1])
        self.assertEqual(row["status"], "confirmed")

    def test_rejection(self):
        self.step()
        self.reply.return_value = "REJECT"
        self.assertEqual(self.step()["status"], "rejected")
        self.step()
        self.github.assert_not_called()
        self.assertEqual(self.deliver.call_count, 2)
        subject, body, msg_id = self.deliver.call_args.args
        self.assertIn(DRAFT["title"], subject)
        self.assertIn("Facebook", body)
        self.assertIn("original Facebook post is unchanged", body)
        self.assertNotIn(DRAFT["body"], body)
        self.assertNotIn(DRAFT["title"], json.dumps(self.db.rows))
        self.assertEqual(self.db.rows[self.key]["rejection_notice"], "sent")
        self.live.assert_not_called()

    def test_rejection_timeout(self):
        self.step()
        self.reply.return_value = "REJECT"
        self.deliver.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.step()
        with self.assertRaises(RuntimeError):
            self.step()
        self.assertEqual(self.db.rows[self.key]["status"], "rejected")
        self.assertEqual(self.deliver.call_count, 2)
        self.github.assert_not_called()

    def test_changed_or_withdrawn(self):
        first = self.step()
        self.reply.return_value = "APPROVE"
        self.load_file.return_value = dict(DRAFT, body="Corrected edition.")
        second = self.step("v2")
        self.assertNotEqual(first["ref"], second["ref"])
        self.assertEqual(second["status"], "pending")
        self.load_file.return_value = None
        self.assertEqual(self.step("v3")["status"], "withdrawn")
        self.reply.assert_not_called()
        self.github.assert_not_called()

    def test_edit_before_write(self):
        self.step()
        self.reply.return_value = "APPROVE"
        self.load_file.side_effect = [DRAFT, None]
        with self.assertRaises(RuntimeError):
            self.step()
        self.github.assert_not_called()

    def test_expired(self):
        self.step()["created"] = 0
        self.assertEqual(self.step()["status"], "expired")
        self.github.assert_not_called()

    def test_no_overwrite(self):
        self.step()
        self.read.return_value = dict(content=review.encoded("unrelated file"))
        self.reply.return_value = "APPROVE"
        with self.assertRaises(RuntimeError):
            self.step()
        self.github.assert_not_called()

    def test_uncertain_delivery(self):
        self.deliver.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.step()
        with self.assertRaises(RuntimeError):
            self.step()
        self.deliver.assert_called_once()
