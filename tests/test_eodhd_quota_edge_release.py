"""Offline release checks for the exact inactive worker replacement."""

import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from scripts import eodhd_quota_edge_release as release
from scripts.release_evidence import digest

FILES = {"index.ts": b"synthetic", "capture_response_v1.mjs": b"helper"}
PINS = {key: digest(value) for key, value in FILES.items()}
OLD = {
    "id": "00000000-0000-4000-8000-000000000001",
    "slug": release.SLUG,
    "status": "ACTIVE",
    "verify_jwt": True,
    "version": 2,
    "ezbr_sha256": "a" * 64,
    "source_sha256": "b" * 64,
}
NEW = {**OLD, "version": 3, "ezbr_sha256": "c" * 64, "source_sha256": "d" * 64}


class QuotaEdgeReleaseTest(unittest.TestCase):
    def test_exact_pins(self):
        value = release.candidate_digest("a" * 40, lambda _, p: Path(p).read_bytes())
        self.assertEqual(len(value), 64)
        with self.assertRaises(ValueError):
            release.source_files({"source_files": {k: v.decode() for k, v in FILES.items()}})

    def test_deploy_and_readback(self):
        calls = []
        replies = iter([(200, OLD), (200, OLD), (201, NEW), (200, NEW)])

        def call(url, **kwargs):
            calls.append((url, kwargs))
            if ".supabase.co/functions/v1/" in url:
                self.assertNotIn("token", kwargs)
                raise HTTPError(url, 401, "denied", {}, None)
            return next(replies)

        with patch.object(release, "SOURCE", PINS):
            result = release.deploy(
                "x" * 20,
                FILES,
                "synthetic",
                OLD,
                call=call,
                before_write=lambda: None,
            )
        self.assertEqual(result["version"], 3)
        self.assertEqual(len(calls), 5)
        self.assertIn(b'"verify_jwt": true', calls[2][1]["data"])

    def test_predecessor_drift_never_writes(self):
        with patch.object(release, "SOURCE", PINS), self.assertRaises(ValueError):
            release.deploy(
                "x" * 20,
                FILES,
                "synthetic",
                OLD,
                call=lambda *_a, **_kw: (200, NEW),
                before_write=lambda: self.fail("write must not be reached"),
            )

    def test_optional_source_hash(self):
        old = {k: v for k, v in OLD.items() if k != "source_sha256"}
        new = {k: v for k, v in NEW.items() if k != "source_sha256"}
        replies = iter([(200, old), (200, old), (201, new), (200, new)])

        def call(url, **kwargs):
            if ".supabase.co/functions/v1/" in url:
                raise HTTPError(url, 401, "denied", {}, None)
            return next(replies)

        with patch.object(release, "SOURCE", PINS):
            self.assertEqual(
                release.deploy(
                    "x" * 20, FILES, "synthetic", old, call=call, before_write=lambda: None
                )["version"],
                3,
            )

    def test_predecessor_optional_source_field(self):
        omitted = {k: v for k, v in OLD.items() if k != "source_sha256"}
        prior = release.metadata(OLD, 2)
        self.assertTrue(release.same_predecessor(omitted, prior))
        self.assertFalse(release.same_predecessor({**OLD, "source_sha256": "f" * 64}, prior))
        self.assertFalse(release.same_predecessor({**OLD, "ezbr_sha256": "f" * 64}, prior))

    def test_predecessor_http_failure_reports_only_status(self):
        stages = []

        def denied(*_args, **_kwargs):
            raise HTTPError("https://example.invalid/private", 403, "sensitive", {}, None)

        with patch.object(release, "SOURCE", PINS), self.assertRaises(HTTPError):
            release.deploy(
                "x" * 20,
                FILES,
                "synthetic",
                OLD,
                call=denied,
                before_write=lambda: self.fail("write must not be reached"),
                checkpoint=stages.append,
            )
        self.assertEqual(
            stages,
            ["PREDECESSOR_EXPECTED_METADATA", "PREDECESSOR_HTTP", "PREDECESSOR_HTTP_STATUS_403"],
        )

    def test_predecessor_response_validation_stage(self):
        stages = []
        with patch.object(release, "SOURCE", PINS), self.assertRaises(ValueError):
            release.deploy(
                "x" * 20,
                FILES,
                "synthetic",
                OLD,
                call=lambda *_a, **_kw: (200, NEW),
                before_write=lambda: self.fail("write must not be reached"),
                checkpoint=stages.append,
            )
        self.assertEqual(stages[-1], "PREDECESSOR_RESPONSE_METADATA")

    def test_non_object_predecessor_fails_closed(self):
        stages = []
        with patch.object(release, "SOURCE", PINS), self.assertRaises(ValueError):
            release.deploy(
                "x" * 20,
                FILES,
                "synthetic",
                OLD,
                call=lambda *_a, **_kw: (200, None),
                before_write=lambda: self.fail("write must not be reached"),
                checkpoint=stages.append,
            )
        self.assertEqual(stages[-1], "PREDECESSOR_RESPONSE_METADATA")

    def test_metadata_rejects_jwt_disabled(self):
        with self.assertRaises(ValueError):
            release.metadata({**NEW, "verify_jwt": False}, 3)
