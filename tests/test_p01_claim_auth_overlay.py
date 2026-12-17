"""Validate the offline overlay's public digest-bound dependency contract."""

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ClaimAuthOverlayTests(unittest.TestCase):
    def test_exact_baseline_dependencies(self):
        manifest = json.loads((ROOT / "architecture/P01-EODHD-CLAIM-AUTH-OVERLAY.json").read_text())
        base = json.loads((ROOT / "architecture/P01-EODHD-WORKER-PATCH-DRAFT.json").read_text())
        self.assertEqual(manifest["base_candidate_sha256"], base["candidate_source_sha256"])
        self.assertEqual(manifest["helper_sha256"], base["helper_sha256"])
        fixture = ROOT / "tests/fixtures/p01_eodhd_caller_auth_runtime.mjs"
        self.assertEqual(
            hashlib.sha256(fixture.read_bytes()).hexdigest(), manifest["fixture_sha256"]
        )
        self.assertEqual(manifest["status"], "OFFLINE_CANDIDATE_NOT_ADMITTED")
        self.assertNotEqual(manifest["candidate_sha256"], manifest["base_candidate_sha256"])
        self.assertEqual(len(manifest["replacements"]), 3)
