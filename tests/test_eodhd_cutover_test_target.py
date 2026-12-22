"""The TEST adapter must not change anything except its gateway target."""

import unittest
from unittest.mock import patch

from scripts import eodhd_all_atomic_cutover_candidate as candidate
from scripts import eodhd_cutover_test_target as adapter
from scripts.eodhd_all_atomic_cutover_candidate import Cutover
from scripts.release_evidence import digest
from tests.test_eodhd_all_atomic_cutover_candidate import LEGACY, TICK, inputs


class TestCutoverTarget(unittest.TestCase):
    def test_real_generator_changes_only_the_gateway_guard(self):
        with (
            patch.object(candidate, "TICK_SHA", digest(TICK.encode())),
            patch.object(candidate, "legacy_successor", return_value=LEGACY.replace("1", "2")),
        ):
            prod = candidate.make_candidate(**inputs())
            test = adapter.make_test_candidate(test_project_ref="t" * 20, **inputs())
            rehearsal = adapter.rollback_rehearsal(test_project_ref="t" * 20, **inputs())
        prod_guard = f"https://{adapter.PRODUCTION_REF}.supabase.co"
        test_guard = f"https://{'t' * 20}.supabase.co"
        self.assertEqual(test.forward.replace(test_guard, prod_guard), prod.forward)
        self.assertEqual(test.inverse, prod.inverse)
        self.assertNotIn("COMMIT;", test.forward + test.inverse)
        self.assertEqual(rehearsal, test.forward + test.inverse + "ROLLBACK;\n")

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

    def test_rehearsal_always_rolls_back_after_inverse(self):
        plan = Cutover("BEGIN;\n-- forward\n", "-- inverse\n")
        with patch.object(adapter, "make_test_candidate", return_value=plan):
            sql = adapter.rollback_rehearsal(test_project_ref="t" * 20)
        self.assertEqual(sql, plan.forward + plan.inverse + "ROLLBACK;\n")

    def test_rehearsal_rejects_transaction_escape(self):
        for plan in (
            Cutover("-- missing transaction\n", ""),
            Cutover("BEGIN;\nCOMMIT;\n", ""),
            Cutover("BEGIN;\nROLLBACK;\n", ""),
            Cutover("BEGIN;\n", "START TRANSACTION;\n"),
            Cutover("BEGIN;\n", "END TRANSACTION;\n"),
            Cutover("BEGIN;\n", "PREPARE TRANSACTION 'name';\n"),
        ):
            with (
                self.subTest(plan=plan),
                patch.object(adapter, "make_test_candidate", return_value=plan),
            ):
                with self.assertRaisesRegex(ValueError, "transaction boundary"):
                    adapter.rollback_rehearsal(test_project_ref="t" * 20)


if __name__ == "__main__":
    unittest.main()
