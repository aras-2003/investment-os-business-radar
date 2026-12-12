"""Pin package scope and reject historical or unexpected migration bytes."""

import json
import unittest
from pathlib import Path

from scripts.nbp_daily_core_candidate import MIGRATIONS, make_forward
from scripts.release_evidence import LEDGER

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "a" * 40


def read(commit, path):
    if commit != COMMIT:
        raise ValueError("Unexpected commit")
    return (ROOT / path).read_bytes()


class NbpDailyCoreCandidateTests(unittest.TestCase):
    def test_exact_incremental_scope(self):
        forward = make_forward(COMMIT, read)
        self.assertEqual(len(MIGRATIONS), 11)
        self.assertEqual(forward, make_forward(COMMIT, read))
        self.assertTrue(forward.startswith("BEGIN;\n"))
        self.assertTrue(forward.endswith("COMMIT;\n"))
        self.assertNotIn("cron.schedule(", forward)
        self.assertNotIn("cron.alter_job(", forward)
        self.assertNotIn("vault.create_secret(", forward)

    def test_changed_artifact_rejected(self):
        path = MIGRATIONS[0][1]
        with self.assertRaises(ValueError):
            make_forward(COMMIT, lambda c, p: b"SELECT 1;" if p == path else read(c, p))

    def test_wrong_order_rejected(self):
        ledger = json.loads(read(COMMIT, LEDGER))
        ledger["migrations"].reverse()
        with self.assertRaises(ValueError):
            make_forward(
                COMMIT,
                lambda c, p: json.dumps(ledger).encode() if p == LEDGER else read(c, p),
            )
