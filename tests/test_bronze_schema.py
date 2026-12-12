"""Negative and positive checks for exact, non-activating Bronze schema DDL."""

import unittest

from scripts.check_bronze_schema import (
    BLS_SCOPE_PROFILE,
    CONTROL_IDENTITY,
    CONTROL_PAIR_PROFILE,
    CONTROL_PROFILE,
    EXPECTED,
    EXPECTED_BLS_SCOPE,
    EXPECTED_CONTROL,
    EXPECTED_CONTROL_PAIR,
    EXPECTED_NBP_DAILY_SCOPE,
    EXPECTED_NBP_SCOPE,
    EXPECTED_SCOPE,
    IDENTITY,
    NBP_DAILY_SCOPE_PROFILE,
    NBP_SCOPE_PROFILE,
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

    def test_control_execution_create_only(self):
        row = contract()
        row.update(
            test_profile=CONTROL_PROFILE,
            layer="control-plane",
            implementation=CONTROL_IDENTITY,
            side_effects=["create_execution_table"],
        )
        self.assertEqual(check_schema(EXPECTED_CONTROL, row), [])
        for changed in (
            EXPECTED_CONTROL.replace("15 minutes", "30 minutes"),
            EXPECTED_CONTROL.replace(
                "request_id bigint NOT NULL UNIQUE", "request_id bigint NOT NULL"
            ),
            EXPECTED_CONTROL.replace("ENABLE ROW LEVEL SECURITY", "DISABLE ROW LEVEL SECURITY"),
            EXPECTED_CONTROL
            + "GRANT SELECT ON investment_os_internal.br_control_execution_v1 TO anon;",
        ):
            with self.subTest(changed=changed):
                self.assertTrue(check_schema(changed, row))
        row["side_effects"].append("grant_access")
        self.assertTrue(check_schema(EXPECTED_CONTROL, row))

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

    def test_exact_bls_history_scope(self):
        row = contract()
        row["test_profile"] = BLS_SCOPE_PROFILE
        row["side_effects"] = ["extend_capture_scope"]
        self.assertEqual(check_schema(EXPECTED_BLS_SCOPE, row), [])
        for changed in (
            EXPECTED_BLS_SCOPE.replace("262144", "1048576"),
            EXPECTED_BLS_SCOPE.replace("BLS_EMP_HISTORY_V1", "UNAPPROVED"),
            EXPECTED_BLS_SCOPE.replace("application/json", "text/html"),
            EXPECTED_BLS_SCOPE.replace("DOL_CLAIMS_PDF", "UNAPPROVED"),
            EXPECTED_BLS_SCOPE
            + "GRANT SELECT ON investment_os_internal.br_bronze_capture_v1 TO anon;",
        ):
            with self.subTest(changed=changed):
                self.assertTrue(check_schema(changed, row))

    def test_exact_nbp_history_scope(self):
        row = contract()
        row["test_profile"] = NBP_SCOPE_PROFILE
        row["side_effects"] = ["extend_capture_scope"]
        self.assertEqual(check_schema(EXPECTED_NBP_SCOPE, row), [])
        for changed in (
            EXPECTED_NBP_SCOPE.replace("524288", "1048576"),
            EXPECTED_NBP_SCOPE.replace("2024-12-12", "2024-12-11"),
            EXPECTED_NBP_SCOPE.replace("static.nbp.pl", "example.com"),
            EXPECTED_NBP_SCOPE.replace("NBP_FX_HISTORY_API_V1", "UNAPPROVED"),
            EXPECTED_NBP_SCOPE.replace("BLS_EMP_HISTORY_V1", "UNAPPROVED"),
            EXPECTED_NBP_SCOPE
            + "GRANT SELECT ON investment_os_internal.br_bronze_capture_v1 TO anon;",
        ):
            with self.subTest(changed=changed):
                self.assertTrue(check_schema(changed, row))

    def test_exact_nbp_daily_scope(self):
        row = contract()
        row["test_profile"] = NBP_DAILY_SCOPE_PROFILE
        row["side_effects"] = ["extend_capture_scope"]
        self.assertEqual(check_schema(EXPECTED_NBP_DAILY_SCOPE, row), [])
        for changed in (
            EXPECTED_NBP_DAILY_SCOPE.replace("65536", "65537"),
            EXPECTED_NBP_DAILY_SCOPE.replace("NBP_FX_DAILY_HTML_V1", "UNAPPROVED"),
            EXPECTED_NBP_DAILY_SCOPE.replace(
                "split_part(source_url,'/',9)", "split_part(source_url,'/',8)"
            ),
            EXPECTED_NBP_DAILY_SCOPE
            + "GRANT SELECT ON investment_os_internal.br_bronze_capture_v1 TO anon;",
        ):
            with self.subTest(changed=changed):
                self.assertTrue(check_schema(changed, row))

    def test_control_pair_scope(self):
        row = contract()
        row.update(
            test_profile=CONTROL_PAIR_PROFILE,
            layer="control-plane",
            implementation=CONTROL_IDENTITY,
            side_effects=["extend_execution_scope"],
        )
        self.assertEqual(check_schema(EXPECTED_CONTROL_PAIR, row), [])
        for changed in (
            EXPECTED_CONTROL_PAIR.replace("secondary_request_id<>request_id", "true"),
            EXPECTED_CONTROL_PAIR.replace("AND claim_sha256 IS NULL", "AND claim_sha256 IS NOT NULL"),
            EXPECTED_CONTROL_PAIR
            + "GRANT SELECT ON investment_os_internal.br_control_execution_v1 TO anon;",
        ):
            with self.subTest(changed=changed):
                self.assertTrue(check_schema(changed, row))
