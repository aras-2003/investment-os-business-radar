"""Exact EODHD terminal guard qualification; no application migration."""

import unittest

from scripts.check_bronze_schema import (
    EODHD_TERMINAL_GUARD_IDENTITY,
    EODHD_TERMINAL_GUARD_PROFILE,
    EXPECTED_EODHD_TERMINAL_GUARD,
    check_schema,
)
from scripts.release_evidence import valid_bundle_scope


def contract():
    return {
        "id": "C.EODHD.GUARD.001",
        "version": "1.0.0",
        "source": "business-radar/control-plane/audit/eodhd_terminal_guard_v1.sql",
        "test_profile": EODHD_TERMINAL_GUARD_PROFILE,
        "layer": "control-plane",
        "class": "atomic",
        "type": "SCHEMA",
        "implementation": EODHD_TERMINAL_GUARD_IDENTITY,
        "status": "PILOT_NOT_CONNECTED",
        "depends_on": ["C.SHARED.EXECUTION.001", "C.SHARED.RETRIEVAL.001", "B.SHARED.CAPTURE.001"],
        "side_effects": ["create_eodhd_terminal_guard"],
        "resource_budget": {
            "max_formatted_loc": 100,
            "relation_reads": 2,
            "writes": 0,
            "network_calls": 0,
        },
    }


class EodhdGuardQualificationTest(unittest.TestCase):
    def test_exact_shape(self):
        self.assertEqual(check_schema(EXPECTED_EODHD_TERMINAL_GUARD, contract()), [])

    def test_reject_mutations(self):
        sql = EXPECTED_EODHD_TERMINAL_GUARD
        for before, after in (
            ("B.EODHD.IUIT.001", "B.EODHD.OTHER.001"),
            ("ORIGINAL_HTTP_BYTES", "DECODED_HTTP_TEXT_UTF8"),
            ("e.control_request_id=NEW.request_id", "true"),
            ("e.response_sha256=c.body_sha256", "true"),
            ("OLD.claimed_at IS NOT NULL", "false"),
            ("NEW.finished_at>clock_timestamp()", "false"),
            ("NEW.state='FAILED' AND EXISTS", "NEW.state='FAILED' AND NOT EXISTS"),
            ("SECURITY INVOKER", "SECURITY DEFINER"),
            (", service_role", ""),
            ("BEFORE INSERT OR UPDATE", "BEFORE INSERT"),
        ):
            with self.subTest(before=before):
                changed = sql.replace(before, after)
                self.assertNotEqual(changed, sql)
                self.assertTrue(check_schema(changed, contract()))

    def test_bundle_and_contract_identity(self):
        row = contract()
        entry = {"path": row["source"], "process_id": row["id"], "contract": row}
        self.assertTrue(valid_bundle_scope(entry))
        self.assertFalse(
            valid_bundle_scope(dict(entry, path="business-radar/control-plane/audit/other.sql"))
        )
        for key, value in (
            ("id", "C.OTHER.GUARD.001"),
            ("version", "2.0.0"),
            ("status", "ACTIVE"),
            ("side_effects", ["create_eodhd_terminal_guard", "grant_access"]),
            ("depends_on", []),
        ):
            changed = dict(row, **{key: value})
            self.assertTrue(check_schema(EXPECTED_EODHD_TERMINAL_GUARD, changed))
            self.assertFalse(valid_bundle_scope(dict(entry, contract=changed)))
