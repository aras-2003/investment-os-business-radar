import copy
import json
import unittest
from pathlib import Path

from scripts.check_quality import allowed_bootstrap_path, validate

MATRIX = json.loads(
    (Path(__file__).resolve().parents[1] / "architecture/quality-matrix.json").read_text()
)


class QualityTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(validate(MATRIX), [])

    def test_missing_model(self):
        matrix = copy.deepcopy(MATRIX)
        matrix["models"].pop()
        self.assertTrue(validate(matrix))

    def test_duplicate_requirement(self):
        matrix = copy.deepcopy(MATRIX)
        matrix["architecture"][1] = matrix["architecture"][0]
        self.assertTrue(validate(matrix))

    def test_fake_pass(self):
        matrix = copy.deepcopy(MATRIX)
        matrix["models"][0]["status"] = "PASS"
        self.assertTrue(validate(matrix))

    def test_fake_reconciliation(self):
        matrix = copy.deepcopy(MATRIX)
        matrix["mode"] = "ACTIVE"
        self.assertTrue(validate(matrix))

    def test_missing_check(self):
        matrix = copy.deepcopy(MATRIX)
        matrix["models"][0]["required_checks"].pop()
        self.assertTrue(validate(matrix))

    def test_missing_release_gate(self):
        matrix = copy.deepcopy(MATRIX)
        matrix["release_gates"].pop()
        self.assertTrue(validate(matrix))

    def test_application_import_blocked(self):
        self.assertFalse(allowed_bootstrap_path("supabase/migrations/one.sql"))
        self.assertFalse(allowed_bootstrap_path("business-radar/gold/model.py"))
        self.assertTrue(allowed_bootstrap_path("tests/fixtures/atomic.sql"))

    def test_exact_deno_diagnostic_scope(self):
        self.assertTrue(allowed_bootstrap_path("tests/fixtures/dol_edge_pdf_candidate.ts"))
        self.assertFalse(allowed_bootstrap_path("tests/fixtures/other.ts"))
        self.assertFalse(allowed_bootstrap_path("business-radar/bronze/dol/worker.ts"))
