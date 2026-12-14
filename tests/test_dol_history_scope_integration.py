import unittest
from pathlib import Path

from scripts.dol_history_package import extend_scope, guard, scope_version


class DOLScopeIntegrationTests(unittest.TestCase):
    def test_exact_v5_v6_preserve_all_existing_predicates(self):
        for version in (5, 6):
            with self.subTest(version=version):
                path = Path(f"business-radar/bronze/shared/capture_schema_v{version}.sql")
                base = path.read_bytes()
                self.assertEqual(scope_version(base), version)
                result = extend_scope(base)
                self.assertTrue(result.startswith(base.decode()[:-7]))
                self.assertEqual(result.count("DOL_CLAIMS_HISTORY_PDF_V1"), 1)
                self.assertEqual("ETFIQ_COMPUTED_PAGE_V1" in result, version == 6)
                with self.assertRaisesRegex(ValueError, "DOL_HISTORY_SCOPE_DRIFT"):
                    extend_scope(base + b"\n")

    def test_baseline_guard_requires_matching_etfiq_scope(self):
        for version, expected in ((5, "false"), (6, "true")):
            sql = guard("a" * 64, "b" * 64, "TEST", version)
            self.assertIn("IS DISTINCT FROM " + expected, sql)
        with self.assertRaisesRegex(ValueError, "DOL_HISTORY_SCOPE_DRIFT"):
            guard("a" * 64, "b" * 64, "TEST", 7)
