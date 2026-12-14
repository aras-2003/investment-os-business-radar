"""Exact v8 scope admission; no application migration or runtime authority."""

import unittest

from scripts.check_bronze_schema import (
    EODHD_SCOPE_PROFILE,
    EXPECTED_DOL_HISTORY_SCOPE,
    EXPECTED_EODHD_SCOPE,
    IDENTITY,
    check_schema,
)


def contract():
    return {
        "id": "B.SHARED.CAPTURE.001",
        "version": "8.0.0",
        "source": "business-radar/bronze/shared/capture_schema_v8.sql",
        "test_profile": EODHD_SCOPE_PROFILE,
        "layer": "bronze",
        "class": "domain",
        "type": "SCHEMA",
        "implementation": IDENTITY,
        "status": "PILOT_NOT_CONNECTED",
        "depends_on": [],
        "side_effects": ["extend_capture_scope"],
        "resource_budget": {
            "max_formatted_loc": 115,
            "relation_reads": 0,
            "writes": 0,
            "network_calls": 0,
        },
    }


class EodhdScopeQualificationTest(unittest.TestCase):
    def test_exact_v8_and_v7_preservation(self):
        self.assertEqual(check_schema(EXPECTED_EODHD_SCOPE, contract()), [])
        prefix = EXPECTED_EODHD_SCOPE.split(
            "        OR (\n            source_profile = 'EODHD_CURRENT_EOD_V1'\n"
        )[0]
        expected = EXPECTED_DOL_HISTORY_SCOPE.removesuffix("    );\n").replace(
            "-- Cumulative v7: preserve v6 and add only two exact dated DOL history PDFs.",
            "-- Cumulative v8: preserve v7 and add only eight exact EODHD current listings.",
            1,
        )
        self.assertEqual(prefix, expected)

    def test_reject_scope_drift(self):
        for changed in (
            EXPECTED_EODHD_SCOPE.replace("EIMI|IUIT", "EIMI|AAPL|IUIT"),
            EXPECTED_EODHD_SCOPE.replace("CLD|DIG", "CLD|DIG|XPL"),
            EXPECTED_EODHD_SCOPE.replace("date-365", "date-366"),
            EXPECTED_EODHD_SCOPE.replace("date-1,", "date-2,"),
            EXPECTED_EODHD_SCOPE.replace("AND isfinite(retrieved_at)", "AND true"),
            EXPECTED_EODHD_SCOPE.replace("1048576", "1048577"),
            EXPECTED_EODHD_SCOPE.replace("NBP_FX_DAILY_HTML_V1", "UNAPPROVED"),
            EXPECTED_EODHD_SCOPE
            + "GRANT SELECT ON investment_os_internal.br_bronze_capture_v1 TO anon;",
        ):
            with self.subTest(changed=changed):
                self.assertNotEqual(changed, EXPECTED_EODHD_SCOPE)
                self.assertTrue(check_schema(changed, contract()))

    def test_reject_unqualified_contract(self):
        for key, value in (
            ("id", "B.EODHD.OTHER.001"),
            ("version", "9.0.0"),
            ("source", "business-radar/bronze/shared/other.sql"),
            ("status", "ACTIVE"),
            ("class", "atomic"),
            ("side_effects", ["extend_capture_scope", "grant_access"]),
        ):
            row = contract()
            row[key] = value
            self.assertTrue(check_schema(EXPECTED_EODHD_SCOPE, row))
