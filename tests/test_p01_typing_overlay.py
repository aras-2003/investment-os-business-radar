"""Type-only P01 overlay maintains the caller-auth artifact boundary."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class P01TypingOverlayTests(unittest.TestCase):
    def test_exact_caller_auth_dependency(self):
        base = json.loads((ROOT / "architecture/P01-EODHD-CLAIM-AUTH-OVERLAY.json").read_text())
        typed = json.loads((ROOT / "architecture/P01-EODHD-TYPING-OVERLAY.json").read_text())
        self.assertEqual(typed["base_candidate_sha256"], base["candidate_sha256"])
        self.assertEqual(typed["helper_sha256"], base["helper_sha256"])
        self.assertNotEqual(typed["candidate_sha256"], base["candidate_sha256"])
        self.assertEqual(typed["status"], "OFFLINE_TYPE_ONLY_CANDIDATE_NOT_ADMITTED")
        self.assertEqual(typed["qualification"]["hosted_exact_typed_candidate"], "NOT_PERFORMED")
