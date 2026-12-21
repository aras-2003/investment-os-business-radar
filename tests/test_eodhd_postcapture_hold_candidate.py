"""Fail-closed contract for the non-admitted post-capture hold."""

import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import eodhd_postcapture_hold_candidate as candidate
from scripts.release_evidence import digest

BASE = Path("business-radar/control-plane/orchestration")
TICK = "CREATE OR REPLACE FUNCTION mock_tick() RETURNS int AS $$SELECT 1$$ LANGUAGE sql;\n"
LEGACY = "CREATE OR REPLACE FUNCTION mock_legacy() RETURNS int AS $$SELECT 1$$ LANGUAGE sql;\n"


class PostCaptureHoldTest(unittest.TestCase):
    def generate(self, **updates):
        params = dict(
            previous_tick=TICK,
            legacy_def=LEGACY,
            tick=(BASE / "tick_v6.sql").read_text(),
            cron="a" * 64,
            wake="b" * 64,
        )
        params.update(updates)
        with (
            patch.object(candidate, "TICK_SHA", digest(TICK.encode())),
            patch.object(candidate, "legacy_successor", return_value=LEGACY),
        ):
            return candidate.make_hold(**params)

    def test_preserves_history_and_keeps_legacy_disabled(self):
        sql = self.generate()
        self.assertIn("P01_HOLD_IN_FLIGHT", sql)
        self.assertIn("P01_HOLD_UNRESOLVED_HISTORY", sql)
        self.assertIn("x.state='FAILED'", sql)
        self.assertIn("r.execution_id IS NULL", sql)
        self.assertIn("WHERE expires_at>clock_timestamp()", sql)
        self.assertIn("DELETE FROM vault.secrets", sql)
        self.assertNotIn("DELETE FROM investment_os_internal", sql)
        self.assertNotIn("DROP FUNCTION", sql)
        self.assertNotIn("COMMIT;", sql)
        self.assertEqual(sql.count("CREATE OR REPLACE FUNCTION mock_tick"), 1)
        self.assertNotIn("CREATE OR REPLACE FUNCTION mock_legacy", sql)
        for ticker in candidate.TICKERS:
            self.assertIn(f"br_control_eodhd_wake_{ticker.lower()}_v1", sql)
            self.assertIn(f"br_control_eodhd_route_{ticker.lower()}_v1", sql)

    def test_requires_exact_predecessor_and_fingerprints(self):
        with self.assertRaisesRegex(ValueError, "predecessor"):
            self.generate(previous_tick=TICK + "-- drift")
        for name in ("cron", "wake"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "fingerprints"):
                self.generate(**{name: "not-a-sha"})


if __name__ == "__main__":
    unittest.main()
