import unittest
from unittest.mock import Mock, patch

from scripts import ivca_archive as monitor


class ArchiveTests(unittest.TestCase):
    def test_readonly_and_deduplication(self):
        client = Mock()
        client.list.return_value = ("OK", [b'(\\Sent) "/" "Outgoing"',
                                           b'(\\Drafts) "/" Drafts', b'(\\HasNoChildren) "/" INBOX',
                                           b'() "/" "Older Mail"'])
        client.select.return_value = ("OK", [b'2'])
        def query(verb, *args):
            if verb == "search":
                self.assertIn("SINCE", args)
                return "OK", [b'12 15']
            self.assertEqual(verb, "fetch")
            self.assertIn("BODY.PEEK[HEADER.FIELDS", args[1])
            sender = b"agency@example.org" if args[0] == b'12' else b"me@example.com"
            return "OK", [(b'header', b'From: ' + sender + b'\r\nSubject: Reply\r\nMessage-ID: <x>\r\n\r\n')]
        client.uid.side_effect = query
        index = {"candidates": {}}
        monitor.collect(client, {"watch": {"since": "2026-12-26", "senders": ["agency@example.org"],
                                          "phrases": ["Reference"]}}, index, "me@example.com")
        self.assertEqual(len(index["candidates"]["watch"]), 1)
        self.assertEqual(client.select.call_count, 2)
        self.assertTrue(all(call.kwargs["readonly"] for call in client.select.call_args_list))

    def test_refuse_stale_index_or_truncated_search(self):
        with patch.object(monitor, "files", return_value=(412, b"", None)) as write:
            with self.assertRaises(ValueError):
                monitor.save({}, '"old"')
            self.assertEqual(write.call_args.args[3]["If-Match"], '"old"')
        with self.assertRaises(ValueError):
            monitor.checked(("NO", [b""]))

    def test_reject_injected_query(self):
        with self.assertRaises(ValueError):
            monitor.quoted("anything\r\n")
        with self.assertRaises(ValueError):
            monitor.files("GET", "../wrong")
