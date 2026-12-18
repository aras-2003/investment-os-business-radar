"""Rehearsal-first executor; no production dispatch or real connection."""

import json
import unittest
from unittest.mock import Mock, patch

from pglast import parse_sql

from scripts.eodhd_stage_executor import SCOPE, execute, prepare_plan
from scripts.eodhd_stage_release import digest
from scripts.eodhd_stage_target import PREFIX, _identity
from scripts.release_packages import require_package
from tests.test_eodhd_stage_target import BASELINE, COMMIT, PRIOR, pins


class ExecutorTests(unittest.TestCase):
    def setUp(self):
        self.rows = pins()
        self.inputs = {
            "schema_version": 1,
            "scope": SCOPE,
            "public_source_commit": COMMIT,
            "qualification_sha256": "a" * 64,
            "baseline_sha256": BASELINE,
            "prior_scope": PRIOR,
            "dependencies": self.rows,
            "cron_sha256": "b" * 64,
        }
        raw = json.dumps(self.inputs).encode()
        with patch(
            "scripts.eodhd_stage_executor.prepare_target_rehearsal",
            return_value=PREFIX + "SELECT 1;\nROLLBACK;\n",
        ):
            self.plan = prepare_plan(COMMIT, raw, digest(raw))
        self.receipt = {
            "status": "REHEARSAL_ONLY",
            "identity": _identity(COMMIT, BASELINE, self.rows),
            "installed": "c" * 64,
            "preserved": "d" * 64,
        }
        self.out = self.receipt["preserved"] + "\n" + json.dumps(self.receipt)

    def test_admitted_only_for_exact_stage_package(self):
        self.assertEqual(require_package("EODHD_STAGE"), "EODHD_STAGE")
        with self.assertRaises(ValueError):
            require_package("EODHD_ACTIVATION")

    def test_input_identity_and_scope(self):
        for changed in (
            {"scope": "ACTIVATE"},
            {"prior_scope": "changed"},
            {"public_source_commit": "b" * 40},
            {"cron_sha256": "bad"},
            {"qualification_sha256": "bad"},
        ):
            raw = json.dumps(self.inputs | changed).encode()
            with self.assertRaises(ValueError):
                prepare_plan(COMMIT, raw, digest(raw))
        with self.assertRaises(ValueError):
            prepare_plan(COMMIT, json.dumps(self.inputs).encode(), "a" * 64)

    def test_rehearsal_inverse_commit_readback(self):
        run = Mock(side_effect=[self.out, self.out, self.out, "P01_DISABLED_STAGE_READBACK_PASS"])
        auth, mark = Mock(return_value=True), Mock()
        receipt, proof = execute(self.plan, authorize=auth, run=run, before_commit=mark)
        self.assertEqual(receipt, self.receipt)
        self.assertEqual(len(proof), 64)
        self.assertEqual(auth.call_count, 2)
        mark.assert_called_once()
        sql = [call.args[0] for call in run.call_args_list]
        for statement in sql:
            parse_sql(statement)
        self.assertTrue(sql[0].endswith("ROLLBACK;\n"))
        self.assertTrue(sql[1].endswith("ROLLBACK;\n"))
        self.assertIn("DROP FUNCTION", sql[1])
        self.assertTrue(sql[2].endswith("COMMIT;\n"))
        self.assertIn("P01_EXECUTOR_RECEIPT_DRIFT", sql[2])
        self.assertNotIn("DROP FUNCTION", sql[2])
        self.assertIn("READ ONLY", sql[3])
        self.assertNotIn("COMMIT;", sql[3])

    def test_authorization_and_precommit_fail_closed(self):
        for outputs, authorization, count in (
            ([self.out], [ValueError("denied")], 0),
            ([self.out], [False], 0),
            (["bad"], [True], 1),
            ([self.out, "bad"], [True], 2),
            ([self.out, self.out], [True, ValueError("drift")], 2),
        ):
            run, mark = Mock(side_effect=outputs), Mock()
            with self.assertRaises(ValueError):
                execute(
                    self.plan,
                    authorize=Mock(side_effect=authorization),
                    run=run,
                    before_commit=mark,
                )
            self.assertEqual(run.call_count, count)
            mark.assert_not_called()

    def test_postcommit_failure_no_retry_or_inverse(self):
        run = Mock(side_effect=[self.out, self.out, self.out, "bad"])
        mark = Mock()
        with self.assertRaises(ValueError):
            execute(self.plan, authorize=Mock(return_value=True), run=run, before_commit=mark)
        mark.assert_called_once()
        self.assertEqual(run.call_count, 4)
