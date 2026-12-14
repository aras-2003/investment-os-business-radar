"""Ensure the shared TEST builder remains a narrow, rollback-only artifact."""

import json
import unittest
from pathlib import Path

from scripts.release_evidence import LEDGER
from scripts.shared_test_convergence import MIGRATIONS, make_rehearsal, verified_sources

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "a" * 40


def read(_commit, path):
    return (ROOT / path).read_bytes()


class SharedTestConvergenceTest(unittest.TestCase):
    def test_exact_inputs_and_rollback(self):
        chunks = verified_sources(COMMIT, read)
        self.assertEqual(len(chunks), 8)
        text = make_rehearsal(COMMIT, read)
        self.assertTrue(text.startswith("BEGIN;"))
        self.assertTrue(text.endswith("ROLLBACK;\n"))
        self.assertNotIn("\nCOMMIT;", text)
        self.assertIn("IN ACCESS EXCLUSIVE MODE", text)
        self.assertIn("TEST_CONVERGENCE_BASELINE", text)
        self.assertIn("TEST_CONVERGENCE_CAPTURE_PRESERVATION", text)
        self.assertIn("TEST_CONVERGENCE_EXECUTION_PRESERVATION", text)
        self.assertIn("TEST_CONVERGENCE_INVENTED_EVIDENCE", text)
        offsets = [text.index(chunk) for chunk in chunks]
        self.assertEqual(offsets, sorted(offsets))

    def test_changed_bytes_fail_closed(self):
        path = MIGRATIONS[0][1]
        with self.assertRaises(ValueError):
            verified_sources(COMMIT, lambda c, p: read(c, p) + b"\n" if p == path else read(c, p))

    def test_ledger_drift_fails_closed(self):
        for field, value in (("status", "ACTIVE"), ("depends_on", []), ("path", "other.sql")):
            with self.subTest(field=field):

                def altered(c, p):
                    raw = read(c, p)
                    if p != LEDGER:
                        return raw
                    ledger = json.loads(raw)
                    row = next(r for r in ledger["migrations"] if r["id"] == MIGRATIONS[0][0])
                    row[field] = value
                    return json.dumps(ledger).encode()

                with self.assertRaises(ValueError):
                    verified_sources(COMMIT, altered)

    def test_invalid_commit(self):
        with self.assertRaises(ValueError):
            make_rehearsal("main", read)
