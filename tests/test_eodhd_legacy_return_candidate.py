"""Contract for the non-admitted six-route legacy recovery candidate."""

import unittest
from unittest.mock import patch

from scripts import eodhd_legacy_return_candidate as candidate

LEGACY = "CREATE OR REPLACE FUNCTION mock_legacy() RETURNS int AS $$SELECT 1$$ LANGUAGE sql;\n"


class LegacyReturnTest(unittest.TestCase):
    def generate(self, **updates):
        params = dict(legacy_def=LEGACY, cron="a" * 64, planner="b" * 64)
        params.update(updates)
        with patch.object(candidate, "legacy_successor", return_value=LEGACY):
            return candidate.make_legacy_return(**params)

    def test_return_is_guarded_and_preserves_history(self):
        sql = self.generate()
        for marker in (
            "P01_RETURN_IN_FLIGHT",
            "P01_RETURN_UNRESOLVED",
            "P01_RETURN_BASELINE",
            "P01_RETURN_LEGACY_NOT_CURRENT",
            "P01_RETURN_VERIFY",
        ):
            self.assertIn(marker, sql)
        self.assertIn("jsonb_array_length(plan->'rows')<>6", sql)
        self.assertIn("r->>'state'='CURRENT'", sql)
        self.assertIn("WHERE expires_at>clock_timestamp()", sql)
        self.assertIn("IN SHARE MODE", sql)
        self.assertNotIn("DELETE FROM", sql)
        self.assertNotIn("DROP FUNCTION", sql)
        self.assertNotIn("COMMIT;", sql)
        self.assertEqual(sql.count("CREATE OR REPLACE FUNCTION mock_legacy"), 1)

    def test_requires_exact_pins(self):
        for name in ("cron", "planner"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "digests"):
                self.generate(**{name: "not-a-sha"})


if __name__ == "__main__":
    unittest.main()
