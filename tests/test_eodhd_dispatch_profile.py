"""Pin exact IUIT closure and ensure the rollback-only generator fails closed."""

import json
import unittest

from scripts.eodhd_dispatch_profiles import DISPATCH_PROFILES
from scripts.p01_direct_receipt_rehearsal import ROOT, sha
from scripts.run_eodhd_dispatch import qualified_sql


class IuitDispatchProfileTest(unittest.TestCase):
    def setUp(self):
        self.ledger = json.loads((ROOT / "architecture/migrations.json").read_text())

    def test_exact_hosted_fixture(self):
        sql = qualified_sql(self.ledger, "p01d_4d13b789")
        self.assertEqual(
            sha(sql + "\n"),
            "d82045fd2e26625f1eda9d85af93e9304d2802062724788c2955af458df4e951",
        )
        self.assertTrue(sql.startswith("BEGIN;"))
        self.assertTrue(sql.endswith("ROLLBACK;"))
        self.assertIn("PASS_IUIT_DISPATCH_ROLLBACK", sql)
        self.assertNotIn("CREATE SCHEMA net;", sql)

    def test_rejects_migration_drift(self):
        for profile in DISPATCH_PROFILES.values():
            ledger = json.loads(json.dumps(self.ledger))
            entry = next(row for row in ledger["migrations"] if row["path"] == profile["source"])
            entry["sha256"] = "0" * 64
            with self.assertRaises(ValueError):
                qualified_sql(ledger, "p01d_4d13b789")

    def test_private_namespace_only(self):
        with self.assertRaises(ValueError):
            qualified_sql(self.ledger, "public")
