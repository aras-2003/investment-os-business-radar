"""Bounded direct HTTPS transport candidate; offline unit tests, no runtime admission."""

import http.client
import ssl
import unittest
from unittest.mock import patch

HOST = "home.treasury.gov"
PATH = "/sites/default/files/interest-rates/yield.xml"
URL = "https://" + HOST + PATH
MAX_BYTES = 1_000_000
TIMEOUT = 15


def fetch_static():
    """One exact GET, direct TLS, no redirects, proxy, credentials, or retry."""
    connection = http.client.HTTPSConnection(
        HOST, port=443, timeout=TIMEOUT, context=ssl.create_default_context()
    )
    try:
        connection.request(
            "GET",
            PATH,
            headers={"Accept": "application/xml, text/xml", "Accept-Encoding": "identity"},
        )
        response = connection.getresponse()
        if response.status != 200 or response.getheader("Location") is not None:
            raise ValueError("Unexpected HTTP status or redirect")
        media = (response.getheader("Content-Type") or "").split(";", 1)[0].strip().lower()
        if media not in {"application/xml", "text/xml"}:
            raise ValueError("Unexpected media type")
        if (response.getheader("Content-Encoding") or "identity").lower() != "identity":
            raise ValueError("Unexpected content encoding")
        length = response.getheader("Content-Length")
        if length is not None and (not length.isascii() or not length.isdecimal()):
            raise ValueError("Invalid content length")
        if length is not None and int(length) > MAX_BYTES:
            raise ValueError("Response exceeds byte budget")
        body = response.read(MAX_BYTES + 1)
        if not body or len(body) > MAX_BYTES or (length is not None and len(body) != int(length)):
            raise ValueError("Invalid response size")
        return body
    finally:
        connection.close()


class TreasuryTransportTests(unittest.TestCase):
    def setUp(self):
        mocked = patch("http.client.HTTPSConnection")
        self.factory = mocked.start()
        self.addCleanup(mocked.stop)
        self.conn = self.factory.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.headers = {"Content-Type": "application/xml"}
        self.response.getheader.side_effect = lambda key: self.headers.get(key)
        self.response.read.return_value = b"<QR_BC_CM/>"

    def test_exact_request_and_budget(self):
        self.assertEqual(fetch_static(), b"<QR_BC_CM/>")
        self.assertEqual(self.factory.call_args.args, (HOST,))
        self.assertEqual(self.factory.call_args.kwargs["port"], 443)
        self.assertEqual(self.factory.call_args.kwargs["timeout"], TIMEOUT)
        self.assertTrue(self.factory.call_args.kwargs["context"].check_hostname)
        self.conn.request.assert_called_once_with(
            "GET",
            PATH,
            headers={"Accept": "application/xml, text/xml", "Accept-Encoding": "identity"},
        )
        self.response.read.assert_called_once_with(MAX_BYTES + 1)
        self.conn.close.assert_called_once()

    def test_redirect_is_never_followed(self):
        self.response.status = 302
        self.headers["Location"] = "https://example.invalid/"
        with self.assertRaises(ValueError):
            fetch_static()
        self.factory.assert_called_once()
        self.conn.request.assert_called_once()
        self.response.read.assert_not_called()
        self.conn.close.assert_called_once()

    def test_reject_content_and_size(self):
        for extra in (
            {"Content-Type": "text/html"},
            {"Content-Encoding": "gzip"},
            {"Content-Length": "1000001"},
            {"Content-Length": "-1"},
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.headers = {"Content-Type": "application/xml"} | extra
                fetch_static()
        self.response.read.assert_not_called()
        self.headers = {"Content-Type": "application/xml"}
        for body in (b"", b"x" * (MAX_BYTES + 1)):
            with self.subTest(size=len(body)), self.assertRaises(ValueError):
                self.response.read.return_value = body
                fetch_static()

    def test_network_failure_is_not_retried(self):
        self.conn.getresponse.side_effect = TimeoutError("synthetic")
        with self.assertRaises(TimeoutError):
            fetch_static()
        self.conn.request.assert_called_once()
        self.conn.close.assert_called_once()
