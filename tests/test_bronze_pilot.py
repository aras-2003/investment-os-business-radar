import copy
import json
import unittest
from pathlib import Path

from scripts.check_bronze_pilot import PILOT, validate

ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / PILOT).read_text()
REGISTRY = json.loads((ROOT / "architecture/processes.json").read_text())


class BronzePilotTests(unittest.TestCase):
    def test_exact_pilot(self):
        self.assertEqual(validate(SQL, REGISTRY), [])

    def test_extra_ddl(self):
        self.assertTrue(validate(SQL + "\nDROP TABLE example;\n", REGISTRY))

    def test_contract_missing_algorithm(self):
        registry = copy.deepcopy(REGISTRY)
        registry["processes"][0]["algorithm"] = ""
        self.assertTrue(validate(SQL, registry))

    def test_wrong_schema(self):
        changed = SQL.replace(
            "CREATE SCHEMA IF NOT EXISTS investment_os_internal",
            "CREATE SCHEMA IF NOT EXISTS unexpected",
        )
        self.assertTrue(validate(changed, REGISTRY))

    def test_unexpected_identity(self):
        changed = SQL.replace("br_bronze_nbp_transport_status_v1", "unexpected_function")
        self.assertTrue(validate(changed, REGISTRY))

    def test_hidden_relation_read(self):
        changed = SQL.replace("END\n$$;", "END FROM public.example\n$$;")
        self.assertNotEqual(changed, SQL)
        self.assertTrue(validate(changed, REGISTRY))
