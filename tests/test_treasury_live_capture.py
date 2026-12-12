"""Offline tests for the real-source integration boundary."""

import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from scripts.treasury_live_capture import HOST, MAX_BYTES, PATH, capture_sql, fetch_snapshot


class LiveCaptureTests(unittest.TestCase):
    def setUp(self):
        mocked = patch("http.client.HTTPSConnection")
        self.factory = mocked.start()
        self.addCleanup(mocked.stop)
        self.conn = self.factory.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.headers = {"Content-Type": "application/xml"}
        self.response.getheader.side_effect = lambda name: self.headers.get(name)
        self.response.read.return_value = b"<synthetic/>"

    def test_exact_request(self):
        body, media, acquired = fetch_snapshot()
        self.assertEqual(body, b"<synthetic/>")
        self.assertEqual(media, "application/xml")
        self.assertEqual(acquired.utcoffset().total_seconds(), 0)
        self.assertEqual(self.factory.call_args.args, (HOST,))
        self.assertTrue(self.factory.call_args.kwargs["context"].check_hostname)
        self.conn.request.assert_called_once_with(
            "GET",
            PATH,
            headers={"Accept": "application/xml, text/xml", "Accept-Encoding": "identity"},
        )
        self.response.read.assert_called_once_with(MAX_BYTES + 1)
        self.conn.close.assert_called_once()

    def test_redirect_and_oversize(self):
        self.response.status = 302
        self.headers["Location"] = "https://example.invalid/"
        with self.assertRaises(ValueError):
            fetch_snapshot()
        self.response.read.assert_not_called()
        self.response.status = 200
        self.headers = {"Content-Type": "application/xml", "Content-Length": "65537"}
        with self.assertRaises(ValueError):
            fetch_snapshot()
        self.response.read.assert_not_called()

    def test_sql_payload_is_base64_and_scope_fixed(self):
        body = b"<synthetic>'$capture$</synthetic>"
        sql = capture_sql(body, "application/xml", datetime(2024, 2, 2, tzinfo=timezone.utc))
        self.assertNotIn(body.decode(), sql)
        self.assertIn("US_TREASURY_STATIC", sql)
        self.assertIn("ON CONFLICT (source_profile,body_sha256) DO NOTHING", sql)
        for media in ("text/html", "application/xml'); DROP TABLE x; --"):
            with self.assertRaises(ValueError):
                capture_sql(body, media, datetime(2024, 2, 2, tzinfo=timezone.utc))
