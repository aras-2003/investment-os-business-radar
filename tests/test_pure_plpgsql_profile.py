import copy
import json
import unittest
from pathlib import Path

from scripts.check_pure_plpgsql import check_expressions, check_function, check_tokens
from scripts.process_profiles import PURE_PLPGSQL, plpgsql_paths, pure_profile_valid

SAMPLE = json.loads(
    (Path(__file__).resolve().parent / "fixtures/pure_plpgsql_profile.json").read_text()
)


class PureProfileTests(unittest.TestCase):
    def test_pure_profile_contract(self):
        row = {
            "test_profile": PURE_PLPGSQL,
            "class": "domain",
            "side_effects": [],
            "depends_on": [],
            "status": "PILOT_NOT_CONNECTED",
            "resource_budget": {"relation_reads": 0, "writes": 0, "network_calls": 0},
        }
        self.assertTrue(pure_profile_valid(row))
        for field, value in (
            ("side_effects", ["write"]),
            ("depends_on", ["another_process"]),
            ("status", "PROD"),
            ("class", "orchestration"),
        ):
            changed = copy.deepcopy(row)
            changed[field] = value
            self.assertFalse(pure_profile_valid(changed))
        row["resource_budget"]["network_calls"] = 1
        self.assertFalse(pure_profile_valid(row))

    def test_only_ledger_registered_paths(self):
        contract = {"test_profile": PURE_PLPGSQL}
        ledger = {"migrations": [{"path": "example.sql", "contract": contract}]}
        self.assertEqual(plpgsql_paths(ledger), {"example.sql": contract})

    def test_sample(self):
        self.assertEqual(check_function(SAMPLE["source"], SAMPLE["contract"]), [])

    def test_reject_implicit_io(self):
        for body in (
            "BEGIN RETURN pg_sleep(1); END;",
            "BEGIN EXECUTE 'SELECT 1'; END;",
            "BEGIN SELECT x INTO y FROM private_table; END;",
            "BEGIN RETURN pg_catalog.abs(1); END;",
            "BEGIN RETURN now(); END;",
            "BEGIN RETURN x::unsafe_type; END;",
        ):
            with self.subTest(body=body):
                self.assertTrue(check_tokens(body))

    def test_embedded_relation_and_clock(self):
        for body in (
            "SELECT 1 FROM example",
            "SELECT current_date",
        ):
            sql = SAMPLE["source"].replace("RETURN abs(value);", f"RETURN ({body});")
            self.assertTrue(check_expressions(sql))

    def test_acl_scope(self):
        sql = SAMPLE["source"].replace(
            "FROM PUBLIC, anon, authenticated", "FROM PUBLIC"
        )
        self.assertIn(
            "ACL revoke must match exact function signature and roles",
            check_function(sql, SAMPLE["contract"]),
        )

    def test_reject_unsafe_function_options(self):
        for text in (
            SAMPLE["source"].replace("IMMUTABLE", "VOLATILE"),
            SAMPLE["source"].replace("SECURITY INVOKER", "SECURITY DEFINER"),
            SAMPLE["source"].replace("SET search_path = ''", "SET search_path = public"),
            SAMPLE["source"].replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION"),
        ):
            with self.subTest(text=text):
                self.assertTrue(check_function(text, SAMPLE["contract"]))
