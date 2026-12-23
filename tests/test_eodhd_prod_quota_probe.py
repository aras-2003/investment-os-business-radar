"""Simulated management API lifecycle, without accessing any hosted credential."""

import unittest
from urllib.error import HTTPError

from scripts.eodhd_prod_quota_probe import SLUG, temporary_probe

META = {
    "slug": SLUG,
    "status": "ACTIVE",
    "verify_jwt": True,
    "id": "a" * 36,
    "version": 1,
    "ezbr_sha256": "b" * 64,
}
PROJECT = "a" * 20


class Management:
    def __init__(self):
        self.row = None
        self.calls = []
        self.fail_delete = False

    def __call__(self, url, method="GET", **kwargs):
        self.calls.append(method)
        if method == "POST":
            self.row = dict(META)
            return 201, self.row
        if method == "DELETE":
            if self.fail_delete:
                return 503, {}
            self.row = None
            return 200, {}
        if self.row is None:
            raise HTTPError(url, 404, "absent", None, None)
        return 200, self.row


class ProbeTest(unittest.TestCase):
    def test_lifecycle_and_cleanup_on_provider_failure(self):
        for fail in (False, True):
            with self.subTest(fail=fail):
                management = Management()
                try:
                    with temporary_probe(PROJECT, "synthetic", "token", lambda: True, management):
                        if fail:
                            raise ValueError("provider unavailable")
                except ValueError:
                    self.assertTrue(fail)
                self.assertIsNone(management.row)
                self.assertEqual(management.calls, ["GET", "POST", "GET", "GET", "DELETE", "GET"])

    def test_existing_endpoint_never_replaced_or_deleted(self):
        management = Management()
        management.row = dict(META)
        with self.assertRaisesRegex(ValueError, "already exists"):
            with temporary_probe(PROJECT, "synthetic", "token", lambda: True, management):
                self.fail("must not reach probe")
        self.assertEqual(management.calls, ["GET"])

    def test_no_access_without_authorization(self):
        management = Management()
        with self.assertRaises(ValueError):
            with temporary_probe(PROJECT, "synthetic", "token", lambda: False, management):
                self.fail("must not reach probe")
        self.assertEqual(management.calls, [])

    def test_cleanup_failure_prevents_return(self):
        management = Management()
        management.fail_delete = True
        with self.assertRaisesRegex(ValueError, "deletion unconfirmed"):
            with temporary_probe(PROJECT, "synthetic", "token", lambda: True, management):
                pass
        self.assertIsNotNone(management.row)

    def test_drift_never_deletes_unowned_endpoint(self):
        management = Management()
        with self.assertRaisesRegex(ValueError, "drift"):
            with temporary_probe(PROJECT, "synthetic", "token", lambda: True, management):
                management.row = META | {"id": "c" * 36}
        self.assertNotIn("DELETE", management.calls)
