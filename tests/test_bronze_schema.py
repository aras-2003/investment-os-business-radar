"""Negative and positive checks for exact, non-activating Bronze schema DDL."""

import unittest

from scripts.check_bronze_schema import (
    EXPECTED,
    EXPECTED_SCOPE,
    IDENTITY,
    PROFILE,
    SCOPE_PROFILE,
    check_schema,
)


def contract():
    return {
        "test_profile": PROFILE,
        "layer": "bronze",
        "class": "atomic",
        "type": "SCHEMA",
        "implementation": IDENTITY,
        "status": "PILOT_NOT_CONNECTED",
        "depends_on": [],
        "side_effects": ["create_capture_table"],
        "resource_budget": {
            "max_formatted_loc": 100,
            "relation_reads": 0,
            "writes": 0,
            "network_calls": 0,
        },
    }


class BronzeSchemaGateTest(unittest.TestCase):
    def test_exact_shape(self):
        self.assertEqual(check_schema(EXPECTED, contract()), [])

    def test_reject_ddl_changes(self):
        for changed in (
            EXPECTED.replace("65536", "65537"),
            EXPECTED.replace("ENABLE ROW LEVEL SECURITY", "DISABLE ROW LEVEL SECURITY"),
            EXPECTED.replace(", service_role", ""),
            EXPECTED + "GRANT SELECT ON investment_os_internal.br_bronze_capture_v1 TO anon;",
            EXPECTED + "DROP TABLE public.market_observations;",
            EXPECTED.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1),
        ):
            with self.subTest(changed=changed):
                self.assertTrue(check_schema(changed, contract()))

    def test_reject_effect_scope(self):
        for key, value in (
            ("layer", "silver"),
            ("implementation", "public.other_table"),
            ("side_effects", ["create_capture_table", "grant_access"]),
            ("status", "ACTIVE"),
        ):
            row = contract()
            row[key] = value
            self.assertTrue(check_schema(EXPECTED, row))

    def test_exact_dol_scope(self):
        row = contract()
        row["test_profile"] = SCOPE_PROFILE
        row["side_effects"] = ["extend_capture_scope"]
        self.assertEqual(check_schema(EXPECTED_SCOPE, row), [])
        for changed in (
            EXPECTED_SCOPE.replace("65536", "65537"),
            EXPECTED_SCOPE.replace("1048576", "4194304"),
            EXPECTED_SCOPE.replace("DOL_CLAIMS_PDF", "UNAPPROVED"),
            EXPECTED_SCOPE.replace("255044462d", "0000000000"),
            EXPECTED_SCOPE + "GRANT SELECT ON investment_os_internal.br_bronze_capture_v1 TO anon;",
        ):
            with self.subTest(changed=changed):
                self.assertTrue(check_schema(changed, row))
