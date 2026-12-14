"""Activation renderer only: exact caller, fail-closed boundaries and readback."""

import unittest
from pathlib import Path

from scripts.treasury_tick_v3_release_candidate import (
    candidate_digest,
    make_forward,
    make_readback,
    make_reverse,
    sources,
)

COMMIT = "a" * 40


def read_source(commit, path):
    return Path(path).read_bytes()


class TreasuryTickV3ReleaseCandidateTests(unittest.TestCase):
    def test_exact_mutation(self):
        _, candidate = sources(COMMIT, read_source)
        forward = make_forward(COMMIT, read_source)
        readback = make_readback(COMMIT, read_source)
        self.assertEqual(forward.count(candidate), 1)
        self.assertEqual(forward.count("CREATE OR REPLACE FUNCTION "), 1)
        self.assertTrue(forward.endswith("COMMIT;\n"))
        self.assertTrue(readback.startswith("BEGIN READ ONLY;"))
        self.assertNotIn("CREATE OR REPLACE FUNCTION ", readback)
        for forbidden in ("net.http_post(", "vault.update_secret", "cron.alter_job"):
            self.assertNotIn(forbidden, forward)
        for guard in (
            "TREASURY_TICK_NOT_DRAINED",
            "TREASURY_TICK_BUSY",
            "TREASURY_TICK_ROUTE_DRIFT",
        ):
            self.assertIn(guard, forward)
        self.assertEqual(len(candidate_digest(COMMIT, read_source)), 64)

    def test_corrective_transaction_is_exact_and_preserves_events(self):
        baseline, candidate = sources(COMMIT, read_source)
        reverse = make_reverse(COMMIT, read_source)
        readback = make_readback(COMMIT, read_source, active=False)
        self.assertEqual(reverse.count(baseline), 1)
        self.assertEqual(reverse.count("CREATE OR REPLACE FUNCTION "), 1)
        self.assertNotIn(candidate, reverse)
        self.assertNotIn("TREASURY_FINALIZER_V3_EVENT_CATALOG", reverse)
        self.assertIn("TREASURY_TICK_NOT_DRAINED", reverse)
        self.assertTrue(reverse.endswith("COMMIT;\n"))
        self.assertTrue(readback.startswith("BEGIN READ ONLY;"))
        self.assertNotIn("CREATE OR REPLACE FUNCTION ", readback)
        for forbidden in ("DELETE FROM", "TRUNCATE ", "DROP TABLE", "cron.alter_job"):
            self.assertNotIn(forbidden, reverse)

    def test_drift_rejected(self):
        with self.assertRaises(ValueError):
            sources(COMMIT, lambda *_: b"tampered")

    def test_registered_source_drift_rejected(self):
        def changed(commit, path):
            value = read_source(commit, path)
            return value + b"\\n" if path.endswith("tick_v5.sql") else value

        with self.assertRaises(ValueError):
            sources(COMMIT, changed)
