"""Negative and positive checks for exact, non-activating Bronze schema DDL."""

import unittest

from scripts.check_bronze_schema import (
    BLS_SCOPE_PROFILE,
    CONTROL_IDENTITY,
    CONTROL_PAIR_PROFILE,
    CONTROL_PROFILE,
    CURRENT_SCOPE_PROFILE,
    DOL_HISTORY_SCOPE_PROFILE,
    DOL_HISTORY_SILVER_IDENTITY,
    DOL_HISTORY_SILVER_PROFILE,
    ETFIQ_SCOPE_PROFILE,
    EXPECTED,
    EXPECTED_BLS_SCOPE,
    EXPECTED_CONTROL,
    EXPECTED_CONTROL_PAIR,
    EXPECTED_CURRENT_SCOPE,
    EXPECTED_DOL_HISTORY_SCOPE,
    EXPECTED_DOL_HISTORY_SILVER,
    EXPECTED_ETFIQ_SCOPE,
    EXPECTED_NBP_SCOPE,
    EXPECTED_RETRIEVAL_EVENT,
    EXPECTED_SCOPE,
    IDENTITY,
    NBP_SCOPE_PROFILE,
    PROFILE,
    RETRIEVAL_EVENT_IDENTITY,
    RETRIEVAL_EVENT_PROFILE,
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

    def test_exact_cumulative_current_scope(self):
        row = contract()
        row["test_profile"] = CURRENT_SCOPE_PROFILE
        row["side_effects"] = ["extend_capture_scope"]
        self.assertEqual(check_schema(EXPECTED_CURRENT_SCOPE, row), [])
        for changed in (
            EXPECTED_CURRENT_SCOPE.replace("200000", "200001"),
            EXPECTED_CURRENT_SCOPE.replace("BLS_EMP_HISTORY_V1", "UNAPPROVED"),
            EXPECTED_CURRENT_SCOPE.replace("NBP_FX_DAILY_HTML_V1", "UNAPPROVED"),
            EXPECTED_CURRENT_SCOPE.replace(
                "split_part(source_url,'/',9)", "split_part(source_url,'/',8)"
            ),
        ):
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
            EXPECTED_CONTROL_PAIR.replace(
                "AND claim_sha256 IS NULL", "AND claim_sha256 IS NOT NULL"
            ),
            EXPECTED_CONTROL_PAIR
            + "GRANT SELECT ON investment_os_internal.br_control_execution_v1 TO anon;",
        ):
            with self.subTest(changed=changed):
                self.assertTrue(check_schema(changed, row))

    def test_exact_etfiq_scope(self):
        row = contract()
        row["test_profile"] = ETFIQ_SCOPE_PROFILE
        row["side_effects"] = ["extend_capture_scope"]
        self.assertEqual(check_schema(EXPECTED_ETFIQ_SCOPE, row), [])
        for changed in (
            EXPECTED_ETFIQ_SCOPE.replace("application/vnd.br.etfiq-computed+json", "text/html"),
            EXPECTED_ETFIQ_SCOPE.replace("https://etfiq.com/markets/", "https://example.invalid/"),
            EXPECTED_ETFIQ_SCOPE.replace("65536", "65537"),
            EXPECTED_ETFIQ_SCOPE.replace("NBP_FX_DAILY_HTML_V1", "UNAPPROVED"),
            EXPECTED_ETFIQ_SCOPE.replace("ETFIQ_COMPUTED_PAGE_V1", "EODHD_CURRENT_EOD_V1"),
        ):
            self.assertTrue(check_schema(changed, row))

    def test_exact_shared_retrieval_schema(self):
        row = contract()
        row.update(
            test_profile=RETRIEVAL_EVENT_PROFILE,
            layer="control-plane",
            implementation=RETRIEVAL_EVENT_IDENTITY,
            depends_on=["B.SHARED.CAPTURE.001", "C.SHARED.EXECUTION.001"],
            side_effects=["create_retrieval_event_table"],
        )
        self.assertEqual(check_schema(EXPECTED_RETRIEVAL_EVENT, row), [])
        for changed in (
            EXPECTED_RETRIEVAL_EVENT.replace("NOT NULL UNIQUE", "NOT NULL"),
            EXPECTED_RETRIEVAL_EVENT.replace("retrieved_at <= recorded_at", "true"),
            EXPECTED_RETRIEVAL_EVENT.replace(
                "ENABLE ROW LEVEL SECURITY", "DISABLE ROW LEVEL SECURITY"
            ),
            EXPECTED_RETRIEVAL_EVENT.replace(", service_role", ""),
            EXPECTED_RETRIEVAL_EVENT.replace(
                "REFERENCES investment_os_internal.br_bronze_capture_v1(capture_id)", ""
            ),
        ):
            self.assertTrue(check_schema(changed, row))
        row["depends_on"] = []
        self.assertTrue(check_schema(EXPECTED_RETRIEVAL_EVENT, row))

    def test_exact_dol_history_scope(self):
        row = contract()
        row.update(
            test_profile=DOL_HISTORY_SCOPE_PROFILE,
            side_effects=["extend_capture_scope"],
        )
        row["class"] = "domain"
        row["resource_budget"]["max_formatted_loc"] = 102
        self.assertEqual(check_schema(EXPECTED_DOL_HISTORY_SCOPE, row), [])
        for changed in (
            EXPECTED_DOL_HISTORY_SCOPE.replace("472088", "472089"),
            EXPECTED_DOL_HISTORY_SCOPE.replace("20251562.pdf", "20251563.pdf"),
            EXPECTED_DOL_HISTORY_SCOPE.replace("9519c724", "9519c725"),
            EXPECTED_DOL_HISTORY_SCOPE.replace("ETFIQ_COMPUTED_PAGE_V1", "UNAPPROVED"),
            EXPECTED_DOL_HISTORY_SCOPE.replace("DOL_CLAIMS_HISTORY_PDF_V1", "DOL_CLAIMS_PDF"),
        ):
            self.assertTrue(check_schema(changed, row))
        row["class"] = "atomic"
        self.assertTrue(check_schema(EXPECTED_DOL_HISTORY_SCOPE, row))

    def test_exact_dol_history_silver(self):
        row = contract()
        row.update(
            test_profile=DOL_HISTORY_SILVER_PROFILE,
            layer="silver",
            implementation=DOL_HISTORY_SILVER_IDENTITY,
            depends_on=["B.SHARED.CAPTURE.001"],
            side_effects=["create_dol_history_research_table"],
        )
        self.assertEqual(check_schema(EXPECTED_DOL_HISTORY_SILVER, row), [])
        for changed in (
            EXPECTED_DOL_HISTORY_SILVER.replace("CHECK (NOT point_in_time_certified)", ""),
            EXPECTED_DOL_HISTORY_SILVER.replace("CHECK (NOT canonical_ingest_authorized)", ""),
            EXPECTED_DOL_HISTORY_SILVER.replace(
                "ENABLE ROW LEVEL SECURITY", "DISABLE ROW LEVEL SECURITY"
            ),
            EXPECTED_DOL_HISTORY_SILVER.replace(", service_role", ""),
            EXPECTED_DOL_HISTORY_SILVER.replace(
                "PRIMARY KEY (capture_id,observation_date)", "PRIMARY KEY (capture_id,release_date)"
            ),
        ):
            self.assertTrue(check_schema(changed, row))
        row["depends_on"] = []
        self.assertTrue(check_schema(EXPECTED_DOL_HISTORY_SILVER, row))
