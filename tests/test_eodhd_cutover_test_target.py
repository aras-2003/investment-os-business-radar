"""The TEST adapter must not change anything except its gateway target."""

import unittest
from unittest.mock import patch

from scripts import eodhd_cutover_test_target as adapter
from scripts.eodhd_all_atomic_cutover_candidate import Cutover


class TestCutoverTarget(unittest.TestCase):
    def test_only_gateway_target_changes(self):
        ref = "t" * 20
        prod = f"IF url IS DISTINCT FROM 'https://{adapter.PRODUCTION_REF}.supabase.co'"
        plan = Cutover(f"BEGIN;\n{prod}\n-- forward\n", "-- inverse\n")
        with patch.object(adapter, "make_candidate", return_value=plan):
            test = adapter.make_test_candidate(test_project_ref=ref)
        expected = f"IF url IS DISTINCT FROM 'https://{ref}.supabase.co'"
        self.assertEqual(test.forward, plan.forward.replace(prod, expected))
        self.assertEqual(test.inverse, plan.inverse)

    def test_invalid_or_production_target_fails_before_generation(self):
        for ref in (adapter.PRODUCTION_REF, "short", "a" * 19 + "'", None):
            with self.subTest(ref=ref), patch.object(adapter, "make_candidate") as generator:
                with self.assertRaises(ValueError):
                    adapter.make_test_candidate(test_project_ref=ref)
                generator.assert_not_called()

    def test_missing_or_duplicate_guard_is_rejected(self):
        guard = f"IF url IS DISTINCT FROM 'https://{adapter.PRODUCTION_REF}.supabase.co'"
        for plan in (Cutover("missing", ""), Cutover(guard + guard, ""), Cutover(guard, guard)):
            with (
                self.subTest(plan=plan),
                patch.object(adapter, "make_candidate", return_value=plan),
            ):
                with self.assertRaisesRegex(ValueError, "target guard"):
                    adapter.make_test_candidate(test_project_ref="t" * 20)


if __name__ == "__main__":
    unittest.main()
