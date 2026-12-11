import copy
import json
import unittest
from pathlib import Path

from scripts.check_bronze_pilot import CAPTURE, CAPTURE_IDENTITY, validate
from scripts.check_quality import allowed_bootstrap_path

ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / CAPTURE).read_text()
REGISTRY = json.loads((ROOT / "architecture/processes.json").read_text())


def check(sql=SQL, registry=REGISTRY):
    return validate(
        sql, registry, pilot=CAPTURE, identity=CAPTURE_IDENTITY, process_id="B.NBP.CAPTURE.003"
    )


class CaptureTests(unittest.TestCase):
    def test_exact_pilot(self):
        self.assertEqual(check(), [])

    def test_unqualified_call(self):
        self.assertTrue(check(SQL.replace("pg_catalog.md5", "md5")))

    def test_external_call(self):
        self.assertTrue(check(SQL.replace("pg_catalog.md5", "net.http_get")))

    def test_other_builtin(self):
        self.assertTrue(check(SQL.replace("pg_catalog.md5", "pg_catalog.lower")))

    def test_relation_read(self):
        changed = SQL.replace(
            "pg_catalog.md5(p_content)\n", "pg_catalog.md5(p_content) FROM public.x\n"
        )
        self.assertTrue(check(changed))

    def test_extra_ddl(self):
        self.assertTrue(check(SQL + "\nDROP TABLE example;\n"))

    def test_missing_contract(self):
        registry = copy.deepcopy(REGISTRY)
        registry["processes"] = [row for row in registry["processes"] if row["source"] != CAPTURE]
        self.assertTrue(check(registry=registry))

    def test_exact_admission(self):
        self.assertTrue(allowed_bootstrap_path(CAPTURE))
        self.assertFalse(allowed_bootstrap_path("business-radar/bronze/nbp/http_adapter.sql"))
