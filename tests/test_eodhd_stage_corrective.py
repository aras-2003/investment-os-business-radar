"""Corrective scope, fingerprint and no automatic execution."""

import unittest

from pglast import parse_sql

from scripts.eodhd_stage_corrective import prepare_corrective
from scripts.eodhd_stage_release import FUNCTIONS, digest

PRIOR = "source_profile = 'SEC_DAILY_INDEX_TEXT_V1'::text"
BASELINE = digest(PRIOR.encode())
INSTALLED = "a" * 64


class CorrectiveTests(unittest.TestCase):
    def test_exact_inverse_only(self):
        sql = prepare_corrective(PRIOR, BASELINE, INSTALLED)
        parse_sql(sql)
        self.assertTrue(sql.endswith("ROLLBACK;\n"))
        self.assertNotIn("COMMIT;", sql)
        self.assertNotIn("CASCADE", sql)
        self.assertNotIn("DELETE FROM", sql)
        self.assertEqual(sql.count("DROP FUNCTION "), len(FUNCTIONS))
        self.assertIn("P01_CORRECTIVE_NOT_INACTIVE", sql)
        self.assertIn("P01_CORRECTIVE_STAGE_DRIFT", sql)
        self.assertIn("P01_CORRECTIVE_CRON_DRIFT", sql)

    def test_reject_baseline_drift(self):
        with self.assertRaises(ValueError):
            prepare_corrective(PRIOR + " OR true", BASELINE, INSTALLED)
        with self.assertRaises(ValueError):
            prepare_corrective(PRIOR, BASELINE, "wrong")

    def test_reject_scope_already_admitted(self):
        prior = PRIOR + " OR source_profile='EODHD_CURRENT_EOD_V1'"
        with self.assertRaises(ValueError):
            prepare_corrective(prior, digest(prior.encode()), INSTALLED)
