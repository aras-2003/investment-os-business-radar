"""Exact DOL Gold SQL admission must not broaden existing runtime profiles."""

import copy
import unittest

from scripts.check_control_runtime import (
    PROFILES,
    check_dol_gold_sql,
    check_runtime,
    runtime_profile_valid,
)

PROFILE = "bounded_dol_gold_history_context_v1"


class DolGoldQualificationTest(unittest.TestCase):
    def contract(self):
        row = copy.deepcopy(PROFILES[PROFILE])
        row.pop("sha256")
        row["test_profile"] = PROFILE
        row["status"] = "PILOT_NOT_CONNECTED"
        return row

    def test_exact_profile_and_negative_contracts(self):
        row = self.contract()
        self.assertTrue(runtime_profile_valid(row))
        for field, value in (
            ("layer", "silver"),
            ("source", "business-radar/gold/unqualified.sql"),
            ("status", "ACTIVE"),
            ("depends_on", []),
            ("side_effects", ["write"]),
            ("test_sha256", "0" * 64),
        ):
            with self.subTest(field=field):
                self.assertFalse(runtime_profile_valid(dict(row, **{field: value})))
        changed = copy.deepcopy(row)
        changed["resource_budget"]["writes"] = 1
        self.assertFalse(runtime_profile_valid(changed))

    def test_unqualified_artifact_digest(self):
        self.assertEqual(
            check_runtime("SELECT 1;", self.contract()),
            ["Bounded runtime digest mismatch"],
        )

    def test_sql_read_only_and_statement_scope(self):
        statement = (
            "CREATE FUNCTION public.synthetic_dol_gold() RETURNS int "
            "LANGUAGE sql STABLE SECURITY INVOKER AS $$ SELECT 1 $$;"
            "REVOKE ALL ON FUNCTION public.synthetic_dol_gold() FROM PUBLIC;"
        )
        self.assertEqual(check_dol_gold_sql(statement), [])
        self.assertTrue(check_dol_gold_sql(statement + "SELECT 1;"))
        self.assertTrue(check_dol_gold_sql(statement.replace("SELECT 1", "SELECT now()")))
        self.assertTrue(
            check_dol_gold_sql(statement.replace("SECURITY INVOKER", "SECURITY DEFINER"))
        )


if __name__ == "__main__":
    unittest.main()
