"""Exact P07 schema and terminal guard scope; no generic routing grant."""

import unittest

from scripts.check_bronze_schema import (
    CONTROL_ETFIQ_PROFILE,
    CONTROL_IDENTITY,
    ETFIQ_TERMINAL_GUARD_IDENTITY,
    ETFIQ_TERMINAL_GUARD_PROFILE,
    EXPECTED_CONTROL_ETFIQ,
    EXPECTED_ETFIQ_TERMINAL_GUARD,
    check_schema,
)
from scripts.release_evidence import valid_bundle_scope


class EtfiqExecutionSchemaTest(unittest.TestCase):
    def contract(self, guard):
        return {
            "id": "C.ETFIQ.GUARD.001" if guard else "C.SHARED.EXECUTION.001",
            "layer": "control-plane",
            "class": "atomic",
            "type": "SCHEMA",
            "implementation": ETFIQ_TERMINAL_GUARD_IDENTITY if guard else CONTROL_IDENTITY,
            "status": "PILOT_NOT_CONNECTED",
            "depends_on": (
                ["C.SHARED.EXECUTION.001", "C.SHARED.RETRIEVAL.001", "B.SHARED.CAPTURE.001"]
                if guard
                else []
            ),
            "side_effects": ["create_etfiq_terminal_guard" if guard else "extend_execution_scope"],
            "resource_budget": {
                "max_formatted_loc": 100,
                "relation_reads": 2 if guard else 0,
                "writes": 0,
                "network_calls": 0,
            },
            "test_profile": ETFIQ_TERMINAL_GUARD_PROFILE if guard else CONTROL_ETFIQ_PROFILE,
            "source": (
                "business-radar/control-plane/audit/etfiq_terminal_guard_v1.sql"
                if guard
                else "business-radar/control-plane/audit/execution_schema_v4.sql"
            ),
        }

    def test_exact_profiles_and_bundle_scope(self):
        for guard, sql in ((False, EXPECTED_CONTROL_ETFIQ), (True, EXPECTED_ETFIQ_TERMINAL_GUARD)):
            row = self.contract(guard)
            self.assertEqual(check_schema(sql, row), [])
            self.assertTrue(
                valid_bundle_scope(
                    {"path": row["source"], "process_id": row["id"], "contract": row}
                )
            )
            self.assertTrue(check_schema(sql, {**row, "status": "ACTIVE"}))
            self.assertTrue(check_schema(sql, {**row, "side_effects": ["grant_access"]}))

    def test_reject_scope_and_terminal_drift(self):
        row = self.contract(False)
        self.assertTrue(check_schema(EXPECTED_CONTROL_ETFIQ.replace("512", "513"), row))
        self.assertTrue(
            check_schema(EXPECTED_CONTROL_ETFIQ.replace("B.ETFIQ.SPY.001", "B.TEST.SPY.001"), row)
        )
        row = self.contract(True)
        self.assertTrue(
            check_schema(
                EXPECTED_ETFIQ_TERMINAL_GUARD.replace(
                    "https://etfiq.com/funds/spy/technical/", "https://etfiq.com/markets/"
                ),
                row,
            )
        )
        self.assertTrue(
            check_schema(
                EXPECTED_ETFIQ_TERMINAL_GUARD.replace("c.recorded_at<=r.recorded_at", "true"),
                row,
            )
        )
