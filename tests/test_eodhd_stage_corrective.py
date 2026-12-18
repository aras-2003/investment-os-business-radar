"""Corrective scope, fingerprint and no automatic execution."""

import json
import unittest

from pglast import parse_sql

from scripts.eodhd_stage_corrective import STAGE_FINGERPRINT, prepare_corrective
from scripts.eodhd_stage_release import FUNCTIONS, digest
from scripts.run_eodhd_stage import assert_corrective_readback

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

    def test_fingerprint_covers_stage_security_and_catalog(self):
        parse_sql(STAGE_FINGERPRINT)
        for marker in (
            "p.proowner",
            "c.relowner",
            "a.attacl",
            "pg_policy",
            "pg_index",
            "convalidated",
        ):
            self.assertIn(marker, STAGE_FINGERPRINT)

    def test_reject_baseline_drift(self):
        with self.assertRaises(ValueError):
            prepare_corrective(PRIOR + " OR true", BASELINE, INSTALLED)
        with self.assertRaises(ValueError):
            prepare_corrective(PRIOR, BASELINE, "wrong")

    def test_reject_scope_already_admitted(self):
        prior = PRIOR + " OR source_profile='EODHD_CURRENT_EOD_V1'"
        with self.assertRaises(ValueError):
            prepare_corrective(prior, digest(prior.encode()), INSTALLED)


class CorrectiveReadbackTests(unittest.TestCase):
    @staticmethod
    def snapshot(hint=False, acl=None, triggers=None, name="eodhd_vintage_receipts", counts=None):
        row = {"oid": 1, "relname": name, "relhastriggers": hint, "relacl": acl}
        catalog = [[row], [], triggers or [], [], []]
        return (json.dumps(catalog) + "\n" + json.dumps(counts or [0]) + "\n").encode()

    def test_only_lazy_fk_parent_hint_allowed(self):
        assert_corrective_readback(self.snapshot(), self.snapshot(hint=True))
        before = self.snapshot(name="unrelated")
        with self.assertRaisesRegex(ValueError, "relation"):
            assert_corrective_readback(before, self.snapshot(hint=True, name="unrelated"))

    def test_reject_actual_trigger_acl_and_data_drift(self):
        before = self.snapshot()
        for after, marker in (
            (self.snapshot(hint=True, triggers=[{"oid": 2}]), "trigger"),
            (self.snapshot(hint=True, acl=["grant"]), "relation"),
            (self.snapshot(hint=True, counts=[1]), "data"),
        ):
            with self.subTest(marker=marker), self.assertRaisesRegex(ValueError, marker):
                assert_corrective_readback(before, after)
