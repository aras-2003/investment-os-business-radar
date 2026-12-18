"""Verify the modern caller candidate remains a digest-bound offline overlay."""

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class P01ModernCallerTests(unittest.TestCase):
    def test_exact_typed_candidate_dependency(self):
        base = json.loads((ROOT / "architecture/P01-EODHD-TYPING-OVERLAY.json").read_text())
        modern = json.loads(
            (ROOT / "architecture/P01-EODHD-MODERN-CALLER-OVERLAY.json").read_text()
        )
        fixture = ROOT / "tests/fixtures/p01_eodhd_modern_caller_runtime.mjs"
        self.assertEqual(modern["base_candidate_sha256"], base["candidate_sha256"])
        self.assertEqual(modern["helper_sha256"], base["helper_sha256"])
        self.assertEqual(hashlib.sha256(fixture.read_bytes()).hexdigest(), modern["fixture_sha256"])
        self.assertNotEqual(modern["candidate_sha256"], base["candidate_sha256"])
        self.assertEqual(modern["status"], "OFFLINE_MODERN_CALLER_CANDIDATE_NOT_ADMITTED")
