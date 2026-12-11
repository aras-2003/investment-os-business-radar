import copy
import json
import unittest
from pathlib import Path

from scripts.check_bronze_pilot import DISPATCH, DISPATCH_IDENTITY, validate
from scripts.check_quality import allowed_bootstrap_path

ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / DISPATCH).read_text()
REGISTRY = json.loads((ROOT / "architecture/processes.json").read_text())


def check(sql=SQL, registry=REGISTRY):
    return validate(
        sql, registry, pilot=DISPATCH, identity=DISPATCH_IDENTITY, process_id="B.NBP.DISPATCH.002"
    )


class DispatchTests(unittest.TestCase):
    def test_exact_pilot(self):
        self.assertEqual(check(), [])

    def test_extra_ddl(self):
        self.assertTrue(check(SQL + "\nDROP TABLE example;\n"))

    def test_unregistered_source(self):
        self.assertFalse(allowed_bootstrap_path("business-radar/bronze/nbp/unknown.sql"))
        self.assertTrue(allowed_bootstrap_path(DISPATCH))

    def test_wrong_identity(self):
        self.assertTrue(check(SQL.replace(DISPATCH_IDENTITY[1], "unexpected")))

    def test_relation_read(self):
        changed = SQL.replace("END\n$$;", "END FROM public.example\n$$;")
        self.assertNotEqual(changed, SQL)
        self.assertTrue(check(changed))

    def test_missing_contract(self):
        registry = copy.deepcopy(REGISTRY)
        registry["processes"] = [row for row in registry["processes"] if row["source"] != DISPATCH]
        self.assertTrue(check(registry=registry))
