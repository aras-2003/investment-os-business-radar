"""Contract checks for the non-admitted activation rehearsal generator."""

import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import eodhd_all_atomic_cutover_candidate as candidate
from scripts.release_evidence import digest

BASE = Path("business-radar/control-plane/orchestration")
TICK = "CREATE OR REPLACE FUNCTION mock_tick() RETURNS int AS $$SELECT 1$$ LANGUAGE sql;\n"
LEGACY = "CREATE OR REPLACE FUNCTION mock_legacy() RETURNS int AS $$SELECT 1$$ LANGUAGE sql;\n"


def inputs():
    return dict(
        plan=(BASE / "eodhd_plan_iuit_slot_v1.sql").read_text(),
        dispatch=(BASE / "eodhd_dispatch_iuit_v1.sql").read_text(),
        reconcile=(BASE / "eodhd_reconcile_iuit_v1.sql").read_text(),
        tick=(BASE / "tick_v6.sql").read_text(),
        legacy_def=LEGACY,
        previous_tick=TICK,
        baseline="a" * 64,
        receipt="b" * 64,
        cron="c" * 64,
        input_pin="d" * 64,
    )


class AtomicCutoverTest(unittest.TestCase):
    def generate(self, **updates):
        params = inputs()
        params.update(updates)
        with (
            patch.object(candidate, "TICK_SHA", digest(TICK.encode())),
            patch.object(candidate, "legacy_successor", return_value=LEGACY.replace("1", "2")),
        ):
            return candidate.make_candidate(**params)

    def test_exact_sixteen_configs_and_no_commit(self):
        plan = self.generate()
        self.assertEqual(plan.forward.count("SELECT vault.create_secret("), 16)
        for name in candidate.NAMES:
            self.assertIn(name, plan.forward)
            self.assertIn(name, plan.inverse)
        self.assertNotIn("COMMIT;", plan.forward + plan.inverse)
        self.assertIn("P01_CUTOVER_PENDING", plan.forward)
        self.assertIn("P01_CUTOVER_CRON_DRIFT", plan.inverse)
        self.assertIn("P01_CUTOVER_INVERSE_AFTER_CAPTURE", plan.inverse)
        self.assertIn("current_setting('br.p01.anon_jwt')", plan.forward)
        self.assertIn("br_p01_eodhd_cutover_input_v1", plan.forward)
        self.assertNotIn(":'p01_", plan.forward)

    def test_gateway_inputs_are_vault_bound(self):
        sql = candidate.route_config("d" * 64)
        self.assertIn("FROM vault.decrypted_secrets", sql)
        self.assertIn("P01_GATEWAY_INPUT", sql)
        self.assertIn("P01_GATEWAY_INPUT_DRIFT", sql)
        self.assertIn("P01_RETENTION_INPUT", sql)
        for ticker in candidate.TICKERS:
            self.assertIn(f"current_setting('br.p01.retention_{ticker.lower()}')", sql)
        self.assertNotIn(":'p01_", sql)

    def test_gateway_input_pin_is_mandatory(self):
        for invalid in ("", "x" * 64, "a" * 63):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "digest"):
                self.generate(input_pin=invalid)

    def test_unqualified_tick_predecessor_rejected(self):
        with self.assertRaisesRegex(ValueError, "predecessor"):
            self.generate(previous_tick=TICK + "-- drift")

    def test_quiet_guard_blocks_every_unexpired_ticket(self):
        plan = self.generate()
        self.assertIn("WHERE expires_at>clock_timestamp()", candidate.QUIET)
        self.assertNotIn("claimed_at IS NULL", candidate.QUIET)
        self.assertIn(candidate.QUIET, plan.forward)
        self.assertIn(candidate.QUIET, plan.inverse)

    def test_unqualified_cron_rejected(self):
        with self.assertRaisesRegex(ValueError, "digests required"):
            self.generate(cron="invalid")

    def test_unqualified_public_source_rejected(self):
        params = inputs()
        with self.assertRaisesRegex(ValueError, "Unqualified source"):
            self.generate(plan=params["plan"] + "\n")
