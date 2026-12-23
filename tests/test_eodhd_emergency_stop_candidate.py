"""Contract checks for the exact emergency containment plan."""

import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import eodhd_emergency_stop_candidate as candidate
from scripts.eodhd_all_atomic_cutover_candidate import TICKERS

BASE = Path("business-radar/control-plane/orchestration")


class EmergencyStopTest(unittest.TestCase):
    def generate(self, **updates):
        params = dict(
            legacy_def="mock",
            tick=(BASE / "tick_v6.sql").read_text(),
            cron="a" * 64,
            wake="b" * 64,
            route="c" * 64,
        )
        params.update(updates)
        with patch.object(candidate, "legacy_successor", return_value="qualified"):
            return candidate.make_emergency_stop(**params)

    def test_all_routes_and_new_claims_are_blocked(self):
        sql = self.generate()
        self.assertIn(candidate.CLAIM_SHA, sql)
        self.assertIn("P01_EMERGENCY_STOP", sql)
        self.assertLess(sql.index("LOCK TABLE"), sql.index(candidate.STOP_CLAIM))
        self.assertLess(sql.index(candidate.STOP_CLAIM), sql.index("DELETE FROM vault.secrets"))
        for ticker in TICKERS:
            self.assertIn(f"br_control_eodhd_wake_{ticker.lower()}_v1", sql)
            self.assertIn(f"br_control_eodhd_route_{ticker.lower()}_v1", sql)
        self.assertNotIn("WHERE state='REQUESTED'", sql)
        self.assertNotIn("DROP FUNCTION", sql)
        self.assertNotIn("DELETE FROM investment_os_internal", sql)
        self.assertNotIn("UPDATE investment_os_internal", sql)
        self.assertNotIn("COMMIT;", sql)
        self.assertNotIn(
            "CREATE OR REPLACE FUNCTION investment_os_internal.br_control_tick_v1", sql
        )

    def test_fingerprints_are_mandatory(self):
        for name in ("cron", "wake", "route"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.generate(**{name: "invalid"})

    def test_approval_is_bound_to_corrective_sql(self):
        from scripts.deploy_eodhd_cutover import approval_id

        evidence = {"action": "EMERGENCY_STOP"}
        plan = self.generate()
        self.assertNotEqual(approval_id(evidence, plan), approval_id(evidence, plan + "-- drift"))
