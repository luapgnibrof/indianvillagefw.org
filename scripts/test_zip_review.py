"""Synthetic records only."""
import unittest
from unittest.mock import Mock, patch
from . import zip_review as job
from .registration_book import Card
from .zip_usps import exact

PARTS = ["", "", "101 Example Street Suite 9", "Test City", "IN", "46000", "US"]
ADDRESS = PARTS[2:6]
RESULT = [["", "101 EXAMPLE ST STE 9", "TEST CITY IN 46000-1234"]]
LINE = "item2.ADR;TYPE=HOME:" + ";".join(PARTS)
RAW = "\r\n".join(["BEGIN:VCARD", "VERSION:3.0", "FN:Sample Person", "UID:test",
                   "item1.ADR:;;102 Other St;Test City;IN;46000;US", LINE, "item2.X-ABLabel:Alt",
                   "NOTE:46000", "END:VCARD", ""])
CARD = Card("/test", '"1"', RAW)
TARGET = job.identity(CARD, PARTS)
CARDS = {CARD.path: CARD}


class ReviewTests(unittest.TestCase):
    def test_full_result(self):
        self.assertEqual(exact(ADDRESS, RESULT), "46000-1234")
        for street, city in [("101 EXAMPLE ST", RESULT[0][2]), ("101 EXAMPLE ST STE 90", RESULT[0][2]),
                             (RESULT[0][1], "TEST CITY IN 46001-1234"), (RESULT[0][1], "TEST CITY OH 46000-1234"),
                             (RESULT[0][1], "TEST CITY IN 46000"), (RESULT[0][1], "OTHER CITY IN 46000-1234")]:
            self.assertIsNone(exact(ADDRESS, [[street, city]]))
        self.assertIsNone(exact(ADDRESS, RESULT * 2))
        self.assertIsNone(exact(ADDRESS, []))

    def test_fixed_selection(self):
        for raw in [RAW.replace("Sample", "New"), RAW.replace("UID:test", "UID:other"),
                    RAW.replace("Suite 9", "Suite 8"), RAW.replace("IN;46000", "OH;46000"),
                    RAW.replace(LINE, LINE + "\r\n" + LINE), RAW.replace("46000;US", "46000-1234;US")]:
            self.assertFalse(job.select({"/test": Card("/test", '"2"', raw)}, [TARGET])[0])
        self.assertEqual(len(job.select(CARDS, [TARGET])[0]), 1)
        with self.assertRaises(ValueError):
            job.target_list({"version": 1, "targets": [TARGET, TARGET]})

    def test_postal_only(self):
        for raw in [RAW, RAW.replace("Suite", "Su\r\n ite")]:
            updated = job.patched(Card("/test", '"1"', raw), TARGET, "46000-1234")
            self.assertEqual(updated, RAW.replace(LINE, LINE.replace("46000", "46000-1234")))
        with self.assertRaises(ValueError):
            job.patched(CARD, TARGET, "99999-1234")

    def test_archive_guard(self):
        with patch.object(job, "files", return_value=(412, b"", None)) as client:
            with self.assertRaises(ValueError):
                job.snapshot(CARDS, "test", "before")
            self.assertEqual(client.call_args.args[3]["If-None-Match"], "*")
        with patch.object(job, "files", side_effect=[(201, b"", '"1"'), (200, b"truncated", '"1"')]):
            with self.assertRaises(ValueError):
                job.snapshot(CARDS, "test", "before")
        with self.assertRaises(ValueError):
            job.files("PUT", job.CONFIG, b"{}")

    @patch.object(job, "state_write", return_value='"pending"')
    @patch.object(job, "read", return_value=({}, '"cfg"'))
    @patch.object(job, "export")
    @patch.object(job, "snapshot")
    def test_backup_and_concurrency(self, backup, export, read, state):
        book = Mock()
        plan = [(CARD, TARGET, "46000-1234")]
        args = book, CARDS, plan, "timestamp", '"cfg"', None
        backup.side_effect = ValueError()
        with self.assertRaises(ValueError):
            job.apply(*args)
        book.put.assert_not_called()
        backup.side_effect = None
        book.read.return_value = Card("/test", '"2"', RAW)
        export.return_value = CARDS
        with self.assertRaises(ValueError):
            job.apply(*args)
        book.put.assert_not_called()
        book.read.return_value = CARD
        saved = Card("/test", '"3"', job.patched(CARD, TARGET, "46000-1234"))
        book.put.return_value = saved
        export.return_value = {"/test": saved}
        backup.reset_mock()
        job.apply(*args)
        book.put.assert_called_once_with("/test", saved.raw, {"If-Match": '"1"'})
        self.assertEqual([call.args[2] for call in backup.call_args_list], ["before", "after"])
        export.return_value = CARDS
        with self.assertRaises(ValueError):
            job.apply(*args)

    def test_pending_blocks_next_attempt(self):
        config = {"enabled": True, "version": 1, "targets": [TARGET]}
        with patch.object(job, "read", side_effect=[(config, '"cfg"'), ({"pending": "run"}, '"1"')]), \
                patch.object(job, "PersonalBook") as conn:
            with self.assertRaises(RuntimeError):
                job.prepare(None)
            conn.assert_not_called()
