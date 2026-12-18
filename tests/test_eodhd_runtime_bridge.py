"""Bounded runtime bridge planner: immutable inputs and inverse boundary."""

import unittest
from pathlib import Path

from pglast import parse_sql

from scripts.eodhd_runtime_bridge import MASKED_STAGE, prepare
from scripts.eodhd_stage_corrective import STAGE_FINGERPRINT


def read(_commit, path):
    return Path(path).read_bytes()


class RuntimeBridgeTests(unittest.TestCase):
    def test_exact_sources_and_transaction_boundaries(self):
        plan = prepare("a" * 40, "b" * 64, "c" * 64, "d" * 64, "e" * 64, "f" * 64, read)
        for sql in (plan.rehearsal(), plan.rehearsal(True)):
            parse_sql(sql)
            self.assertTrue(sql.startswith("BEGIN;"))
            self.assertTrue(sql.endswith("ROLLBACK;\n"))
            self.assertNotIn("COMMIT;", sql)
        self.assertNotIn("DROP FUNCTION", plan.rehearsal())
        self.assertIn("DROP FUNCTION public.br_worker_claim_eodhd_v1", plan.rehearsal(True))
        self.assertNotEqual(MASKED_STAGE, STAGE_FINGERPRINT)
        self.assertIn("P01_RUNTIME_RESTORE", plan.rehearsal(True))

    def test_pin_and_source_drift(self):
        with self.assertRaises(ValueError):
            prepare("a" * 40, "bad", "c" * 64, "d" * 64, "e" * 64, "f" * 64, read)
        with self.assertRaises(ValueError):
            prepare(
                "a" * 40, "b" * 64, "c" * 64, "d" * 64, "e" * 64, "f" * 64, lambda *_: b"SELECT 1;"
            )


class RuntimeBridgeExecutorTests(unittest.TestCase):
    def setUp(self):
        self.plan = prepare("a" * 40, "b" * 64, "c" * 64, "d" * 64, "e" * 64, "f" * 64, read)

    def test_exact_commit_boundaries(self):
        from scripts.eodhd_runtime_bridge_release import execute

        calls = []
        started = []

        def run(sql):
            parse_sql(sql)
            calls.append(sql)
            return "a" * 64

        receipt = execute(
            self.plan, authorize=lambda: True, run=run, before_commit=lambda: started.append(True)
        )
        self.assertEqual(len(receipt), 64)
        self.assertEqual(started, [True])
        self.assertEqual(len(calls), 4)
        self.assertTrue(calls[0].endswith("ROLLBACK;\n"))
        self.assertIn(self.plan.inverse, calls[1])
        self.assertTrue(calls[1].endswith("ROLLBACK;\n"))
        self.assertTrue(calls[2].endswith("COMMIT;\n"))
        self.assertIn("P01_RUNTIME_RECEIPT_DRIFT", calls[2])
        self.assertTrue(calls[3].startswith("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;"))

    def test_denial_and_mismatch_never_retry(self):
        from unittest.mock import Mock

        from scripts.eodhd_runtime_bridge_release import execute

        for authorization, outputs, expected, writes in (
            ([False], [], 0, 0),
            ([True], ["bad"], 1, 0),
            ([True], ["a" * 64, "b" * 64], 2, 0),
            ([True, False], ["a" * 64] * 2, 2, 0),
            ([True, True], ["a" * 64] * 2 + ["b" * 64], 3, 1),
            ([True, True], ["a" * 64] * 3 + ["b" * 64], 4, 1),
        ):
            run = Mock(side_effect=outputs)
            started = Mock()
            with self.assertRaises(ValueError):
                execute(
                    self.plan,
                    authorize=Mock(side_effect=authorization),
                    run=run,
                    before_commit=started,
                )
            self.assertEqual(run.call_count, expected)
            self.assertEqual(started.call_count, writes)

    def test_candidate_pin_and_package(self):
        from scripts.eodhd_runtime_bridge_release import PACKAGE, candidate_digest
        from scripts.release_packages import require_package

        self.assertEqual(require_package(PACKAGE), PACKAGE)
        self.assertNotEqual(candidate_digest("a" * 40, read), candidate_digest("b" * 40, read))
        with self.assertRaises(ValueError):
            candidate_digest("a" * 40, lambda *_: b"bad")

    def test_evidence_binds_prior_stage_receipt_and_hold(self):
        from datetime import datetime, timezone
        from unittest.mock import patch

        from scripts.eodhd_runtime_bridge_release import (
            REVIEWS,
            SCOPE,
            canonical,
            digest,
            validate_evidence,
        )

        now = datetime.now(timezone.utc)
        record = {"receipt": {"installed": "b" * 64, "preserved": "c" * 64}}
        evidence = {
            "scope": SCOPE,
            "commit": "a" * 40,
            "candidate_sha256": "d" * 64,
            "project_ref": "x" * 20,
            "activation_allowed": False,
            "transport_hold": True,
            "stage_scope": "CLAIM_BRIDGE_ONLY",
            "stage_receipt": record,
            "cron_sha256": "e" * 64,
            "masked_stage_sha256": "f" * 64,
            "private_schema_sha256": "0" * 64,
            "reviewed_at": now.isoformat(),
            "reviews": dict.fromkeys(REVIEWS, "synthetic"),
            "rulesets": {},
        }
        with patch("scripts.eodhd_runtime_bridge_release.STAGE_RECEIPT", digest(canonical(record))):
            validate_evidence(evidence, "a" * 40, "d" * 64, now)
            for change in (
                {"activation_allowed": True},
                {"transport_hold": False},
                {"stage_receipt": {"receipt": {}}},
                {"cron_sha256": "oops"},
                {"reviewed_at": "2000-01-01T00:00:00+00:00"},
            ):
                with self.assertRaises(ValueError):
                    validate_evidence(evidence | change, "a" * 40, "d" * 64, now)
