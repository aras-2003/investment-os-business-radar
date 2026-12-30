"""Exact incremental stage source pin; no production dispatch."""

import json
import unittest
from pathlib import Path

from scripts import etfiq_stage_v2_candidate as candidate

COMMIT = "a" * 40


def checkout_read(_commit, path):
    return Path(path).read_bytes()


class EtfiqStageV2CandidateTests(unittest.TestCase):
    def test_exact_source_closure(self):
        self.assertEqual(candidate.candidate_digest(COMMIT, checkout_read), candidate.PIN_SHA256)

    def test_pin_and_predecessor_drift_fail_closed(self):
        for target in (candidate.PIN, candidate.stage.SOURCE_PIN):
            with self.subTest(target=target), self.assertRaises(ValueError):
                candidate.candidate_digest(
                    COMMIT,
                    lambda commit, path: (
                        checkout_read(commit, path) + (b" " if path == target else b"")
                    ),
                )

    def test_successor_sql_drift_fails_closed(self):
        def read(commit, path):
            raw = checkout_read(commit, path)
            return raw + b" " if path.endswith("finalize_etfiq_batch_v2.sql") else raw

        with self.assertRaisesRegex(ValueError, "artifact digest mismatch"):
            candidate.candidate_digest(COMMIT, read)

    def test_ledger_dependency_drift_fails_closed(self):
        def read(commit, path):
            raw = checkout_read(commit, path)
            if path != "architecture/migrations.json":
                return raw
            ledger = json.loads(raw)
            row = next(x for x in ledger["migrations"] if x["id"] == candidate.SUCCESSOR)
            row["depends_on"].remove(candidate.PREDECESSOR)
            return json.dumps(ledger).encode()

        with self.assertRaisesRegex(ValueError, "Invalid ETFIQ v2 source closure"):
            candidate.candidate_digest(COMMIT, read)
