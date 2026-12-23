import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.check_gitleaks_exception import REVIEWED, valid_ignore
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
        self.assertTrue(allowed_bootstrap_path("scripts/eodhd_cutover_quota_probe.ts"))
        self.assertFalse(allowed_bootstrap_path("scripts/eodhd_other_probe.ts"))
        self.assertFalse(allowed_bootstrap_path("tests/fixtures/other.ts"))
        self.assertFalse(allowed_bootstrap_path("business-radar/bronze/dol/worker.ts"))

    def test_exact_historical_scanner_exception(self):
        self.assertTrue(allowed_bootstrap_path(".gitleaksignore"))
        self.assertFalse(allowed_bootstrap_path(".gitleaks.toml"))
        with TemporaryDirectory() as directory:
            path = Path(directory) / ".gitleaksignore"
            self.assertFalse(valid_ignore(path))
            path.write_text(REVIEWED + "\n", encoding="ascii")
            self.assertTrue(valid_ignore(path))
            path.write_text(REVIEWED.splitlines()[0] + "\n", encoding="ascii")
            self.assertFalse(valid_ignore(path))
            path.write_text(REVIEWED + "\nother:rule:1\n", encoding="ascii")
            self.assertFalse(valid_ignore(path))
            path.write_text(REVIEWED.split(":", 1)[1] + "\n", encoding="ascii")
            self.assertFalse(valid_ignore(path))
            path.write_text(REVIEWED + "\n", encoding="ascii")
            link = path.with_name("linked")
            link.symlink_to(path)
            self.assertFalse(valid_ignore(link))
