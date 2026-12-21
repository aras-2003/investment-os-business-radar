"""Offline gate for exact eight-route successor derivations."""

import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import eodhd_all_cutover_candidate as c

BASE = Path("business-radar/control-plane/orchestration")


class AllCutoverCandidateTest(unittest.TestCase):
    def source(self, name):
        return (BASE / (name + ".sql")).read_text()

    def test_exact_scope(self):
        self.assertEqual(len(set(c.PROCESSES)), 8)
        self.assertNotIn("VUSD", c.PROCESS_ARRAY)
        self.assertNotIn("XPL", c.PROCESS_ARRAY)
        self.assertIn("CLD", c.PROCESS_ARRAY)
        self.assertIn("DIG", c.PROCESS_ARRAY)

    def test_legacy_filter_exact(self):
        old = "SELECT x " + c.LEGACY_ANCHOR
        with patch.object(c, "LEGACY_SHA", c.digest(old.encode())):
            self.assertTrue(
                c.legacy_successor(old).endswith(
                    f"coalesce(x->>'ticker','') NOT IN ({c.TICKER_LIST})"
                )
            )
            with self.assertRaises(ValueError):
                c.legacy_successor(old + " ")

    def test_plan_is_instrument_specific(self):
        new = c.plan_successor(self.source("eodhd_plan_iuit_slot_v1"))
        self.assertEqual(new.count("process_id=p_process_id"), 2)
        self.assertIn("ticker=split_part(p_process_id,'.',3)", new)
        self.assertIn("SLOT_USED", new)

    def test_dispatch_and_reconcile_use_exact_generic_route(self):
        dispatch = c.dispatch_successor(self.source("eodhd_dispatch_iuit_v1"))
        reconcile = c.reconcile_successor(self.source("eodhd_reconcile_iuit_v1"))
        self.assertIn("br_eodhd_plan_slot_v2(process_code,p_time)", dispatch)
        self.assertIn("reserved_calls>18", dispatch)
        self.assertIn("route->>'symbol'", reconcile)
        self.assertIn("route->'codes'->>0", reconcile)
        self.assertIn("route->'codes'->>1", reconcile)
        self.assertIn("x.slot_at<=p_time", reconcile)

    def test_tick_priorities_and_unknown_pending(self):
        new = c.tick_successor(self.source("tick_v6"))
        self.assertIn("NOT process_id=ANY(ARRAY[treasury,nbp,bls]||eodhd_routes)", new)
        self.assertIn("FOREACH route IN ARRAY eodhd_routes", new)
        self.assertLess(new.index("treasury_result:="), new.index("nbp_result:="))
        self.assertLess(new.index("nbp_result:="), new.index("bls_result:="))
        self.assertLess(new.index("bls_result:="), new.index("FOREACH route"))
        self.assertIn("BLOCKED_SILVER", new)

    def test_all_source_drift_rejected(self):
        for name, fn in zip(
            c.PINS,
            (c.plan_successor, c.dispatch_successor, c.reconcile_successor, c.tick_successor),
        ):
            with self.assertRaises(ValueError):
                fn(self.source(name) + " ")
