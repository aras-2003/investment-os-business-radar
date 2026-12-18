"""Pin exact EODHD-only additive branch and refuse ambiguous baselines."""

import unittest
from pathlib import Path

from pglast import parse_sql

from scripts import eodhd_stage_scope as scope

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "a" * 40


def read(_commit, path):
    return (ROOT / path).read_bytes()


class ScopeUnionTests(unittest.TestCase):
    def test_exact_disjunct_only(self):
        predicate = scope.eodhd_predicate(COMMIT, read)
        parse_sql("SELECT " + predicate)
        self.assertIn("EODHD_CURRENT_EOD_V1", predicate)
        self.assertIn("IUIT", predicate)
        self.assertNotIn("SEC_DAILY_INDEX_TEXT_V1", predicate)
        self.assertNotIn("US_TREASURY_STATIC", predicate)
        self.assertNotIn("DOL_CLAIMS_HISTORY_PDF_V1", predicate)

    def test_pinned_source_rejects_drift(self):
        with self.assertRaisesRegex(ValueError, "source drift"):
            scope.eodhd_predicate(COMMIT, lambda commit, path: read(commit, path) + b"\n")

    def test_exact_baseline_and_transaction(self):
        sql = scope.prepare_union_rehearsal(COMMIT, "b" * 64, read)
        parse_sql(sql)
        self.assertTrue(sql.endswith("ROLLBACK;\n"))
        self.assertNotIn("COMMIT;", sql)
        self.assertIn("ACCESS EXCLUSIVE", sql)
        self.assertIn("P01_SCOPE_BASELINE_DRIFT", sql)
        self.assertIn("CHECK ((%s) OR (%s))", sql)

    def test_reject_unsafe_baseline(self):
        for value in ("", "b" * 63, "x" * 64, "'" * 64):
            with self.assertRaises(ValueError):
                scope.prepare_union_rehearsal(COMMIT, value, read)
