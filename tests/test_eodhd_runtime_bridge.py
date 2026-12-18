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
