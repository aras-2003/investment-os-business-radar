"""Offline target planner input, scope, and receipt qualification."""

import unittest
from unittest.mock import patch

from pglast import parse_sql

from scripts.eodhd_stage_release import digest
from scripts.eodhd_stage_target import (
    COMPONENTS,
    IDENTITIES,
    PREFIX,
    _identity,
    inventory_sql,
    prepare_target_corrective,
    prepare_target_rehearsal,
    validate_inventory,
)

COMMIT = "a" * 40
PRIOR = "source_profile = 'SEC_DAILY_INDEX_TEXT_V1'::text"
BASELINE = digest(PRIOR.encode())


def pins():
    return [
        {
            "id": identity,
            "kind": kind,
            "owner": "synthetic_owner",
            **dict.fromkeys(COMPONENTS, "b" * 64),
        }
        for identity, kind in IDENTITIES.items()
    ]


def receipt(rows):
    return {
        "status": "REHEARSAL_ONLY",
        "identity": _identity(COMMIT, BASELINE, rows),
        "installed": "c" * 64,
        "preserved": "d" * 64,
    }


class TargetTests(unittest.TestCase):
    def test_inventory_and_mask_parse(self):
        for mode in (False, True):
            parse_sql(inventory_sql(mode))
        self.assertNotIn("AND NOT (c.oid", inventory_sql())
        self.assertEqual(inventory_sql(True).count("AND NOT (c.oid"), 2)

    def test_exact_pins_required(self):
        rows = pins()
        self.assertEqual(len(validate_inventory(rows)), 14)
        for invalid in (rows[:-1], [rows[0]] * 14, [dict(rows[0], acl_sha="bad"), *rows[1:]]):
            with self.assertRaises(ValueError):
                validate_inventory(invalid)

    def test_inverse_receipt_bound(self):
        rows = pins()
        sql = prepare_target_corrective(COMMIT, PRIOR, BASELINE, rows, receipt(rows))
        parse_sql(sql)
        self.assertTrue(sql.endswith("ROLLBACK;\n"))
        self.assertIn("P01_TARGET_INVERSE_READBACK_DRIFT", sql)
        self.assertNotIn("COMMIT;", sql)
        wrong = dict(receipt(rows), identity="e" * 64)
        with self.assertRaises(ValueError):
            prepare_target_corrective(COMMIT, PRIOR, BASELINE, rows, wrong)

    @patch("scripts.eodhd_stage_target.union_block", return_value="SELECT 1;\n")
    @patch("scripts.eodhd_stage_target.prepare_rehearsal")
    def test_forward_rollback_only(self, mock_plan, _mock_union):
        mock_plan.return_value.sql = PREFIX + "SELECT 2;\nROLLBACK;\n"
        sql = prepare_target_rehearsal(COMMIT, BASELINE, pins())
        parse_sql(sql)
        self.assertTrue(sql.endswith("ROLLBACK;\n"))
        self.assertIn("P01_TARGET_DEPENDENCY_CHANGED", sql)
        self.assertNotIn("COMMIT;", sql)
