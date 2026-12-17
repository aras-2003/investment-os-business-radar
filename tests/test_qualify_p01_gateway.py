"""Synthetic transport tests for the owner-run P01 gateway qualifier."""

import json
import unittest
from urllib.error import HTTPError

from scripts import qualify_p01_gateway as runner

PROJECT = "a" * 20
SLUG = "br-p01-gateway-test-" + "0" * 16
FILES = {name: b"synthetic only" for name in runner.FILES}


class FixtureAPI:
    def __init__(
        self,
        *,
        signed_failure=False,
        unsigned_allowed=False,
        preexisting=False,
        cleanup_drift=False,
    ):
        self.live = preexisting
        self.signed_failure = signed_failure
        self.unsigned_allowed = unsigned_allowed
        self.cleanup_drift = cleanup_drift
        self.calls = []
        self.reads = 0

    def metadata(self):
        return {
            "slug": SLUG,
            "status": "ACTIVE",
            "verify_jwt": True,
            "version": 1,
            "id": "00000000-0000-4000-8000-000000000001",
            "ezbr_sha256": "a" * 64,
        }

    def __call__(self, url, method="GET", token=None, data=None, content_type=None):
        target = (
            "gateway"
            if "/functions/v1/" in url
            else ("deploy" if "/deploy?" in url else "metadata")
        )
        self.calls.append((method, target, token))
        if target == "deploy":
            self.live = True
            return 201, self.metadata()
        if target == "metadata":
            if method == "DELETE":
                self.live = False
                return 204, None
            if not self.live:
                raise HTTPError(url, 404, "absent", {}, None)
            self.reads += 1
            row = self.metadata()
            if self.cleanup_drift and self.reads >= 2:
                row["ezbr_sha256"] = "b" * 64
            return 200, row
        if token is None:
            if self.unsigned_allowed:
                return 200, {}
            raise HTTPError(url, 401, "unsigned", {}, None)
        if self.signed_failure:
            raise HTTPError(url, 500, "fixture failed", {}, None)
        return 200, {
            "status": "PASS",
            "scope": "P01_SYNTHETIC_GATEWAY",
            "live_provider_requests": 0,
            "live_database_requests": 0,
            "positives": [
                {"ticker": ticker, "outcome": "PASS", "sessions": 250, "provider_fixture_calls": 2}
                for ticker in sorted(runner.ROUTES)
            ],
            "negatives": [
                {"case": case, "outcome": "BLOCKED"} for case in sorted(runner.DENIALS)
            ],
        }


class GatewayQualificationTest(unittest.TestCase):
    def run_qualification(self, api):
        return runner.qualify(api, PROJECT, "management", "anon", FILES, SLUG)

    def test_exact_lifecycle(self):
        api = FixtureAPI()
        result = self.run_qualification(api)
        self.assertEqual(result["positive"], 8)
        self.assertEqual(result["negative"], 9)
        self.assertFalse(api.live)
        self.assertEqual(
            api.calls,
            [
                ("GET", "metadata", "management"),
                ("POST", "deploy", "management"),
                ("GET", "metadata", "management"),
                ("POST", "gateway", None),
                ("POST", "gateway", "anon"),
                ("GET", "metadata", "management"),
                ("DELETE", "metadata", "management"),
                ("GET", "metadata", "management"),
            ],
        )

    def test_signed_failure_still_cleans(self):
        api = FixtureAPI(signed_failure=True)
        with self.assertRaises(HTTPError):
            self.run_qualification(api)
        self.assertFalse(api.live)

    def test_unsigned_accepted_still_cleans(self):
        api = FixtureAPI(unsigned_allowed=True)
        with self.assertRaises(ValueError):
            self.run_qualification(api)
        self.assertFalse(api.live)
        self.assertNotIn(("POST", "gateway", "anon"), api.calls)

    def test_preexisting_never_overwritten(self):
        api = FixtureAPI(preexisting=True)
        with self.assertRaises(ValueError):
            self.run_qualification(api)
        self.assertEqual(api.calls, [("GET", "metadata", "management")])

    def test_drift_never_deleted(self):
        api = FixtureAPI(cleanup_drift=True)
        with self.assertRaises(ValueError):
            self.run_qualification(api)
        self.assertTrue(api.live)
        self.assertNotIn(("DELETE", "metadata", "management"), api.calls)

    def test_payload_bounds(self):
        with self.assertRaises(ValueError):
            runner.multipart({**FILES, "extra": b"x"}, SLUG)
        with self.assertRaises(ValueError):
            runner.multipart({**FILES, "index.ts": b"x" * (128 * 1024 + 1)}, SLUG)

    def test_service_role_is_rejected(self):
        import base64

        payload = (
            base64.urlsafe_b64encode(
                json.dumps({"role": "service_role", "ref": PROJECT, "exp": 9999999999}).encode()
            )
            .decode()
            .rstrip("=")
        )
        with self.assertRaises(ValueError):
            runner.validate_jwt("header." + payload + ".signature", PROJECT)


if __name__ == "__main__":
    unittest.main()
