import json
import unittest
from pathlib import Path

from scripts.release_evidence import LEDGER, digest
from scripts.treasury_core_candidate import MIGRATIONS, make_forward

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "a" * 40


class TreasuryCoreCandidateTests(unittest.TestCase):
    def setUp(self):
        self.ledger = json.loads((ROOT / LEDGER).read_text())
        self.files = {path: (ROOT / path).read_bytes() for _, path, _, _ in MIGRATIONS}

    def read(self, commit, path):
        if path == LEDGER:
            return json.dumps(self.ledger).encode()
        return self.files[path]

    def test_exact_core_candidate(self):
        forward = make_forward(COMMIT, self.read)
        self.assertTrue(forward.startswith("BEGIN;"))
        self.assertTrue(forward.endswith("COMMIT;\n"))
        self.assertIn("TREASURY_CORE_TARGET_DRIFT", forward)
        self.assertIn("TREASURY_CORE_POSTCONDITION", forward)
        self.assertIn("BLOCKED_CONFIGURATION", forward)
        self.assertNotIn("CREATE TABLE investment_os_internal.br_bronze_capture_v1", forward)
        self.assertNotIn("CREATE FUNCTION public.br_worker_claim_treasury_v1", forward)
        self.assertNotIn("cron.schedule(", forward)
        self.assertEqual(len(MIGRATIONS), 9)
        self.assertEqual(digest(forward.encode()), digest(make_forward(COMMIT, self.read).encode()))
        offsets = [forward.index(self.files[path].decode()) for _, path, _, _ in MIGRATIONS]
        self.assertEqual(offsets, sorted(offsets))

    def test_reject_modified_bytes_and_ledger(self):
        identity, path, _, _ = MIGRATIONS[-1]
        self.files[path] += b"-- unexpected"
        row = next(item for item in self.ledger["migrations"] if item["id"] == identity)
        row["sha256"] = digest(self.files[path])
        with self.assertRaises(ValueError):
            make_forward(COMMIT, self.read)

    def test_reject_missing_and_out_of_order(self):
        self.ledger["migrations"].reverse()
        with self.assertRaises(ValueError):
            make_forward(COMMIT, self.read)
        self.ledger["migrations"].reverse()
        self.ledger["migrations"] = [
            row for row in self.ledger["migrations"] if row["id"] != MIGRATIONS[-1][0]
        ]
        with self.assertRaises(ValueError):
            make_forward(COMMIT, self.read)
