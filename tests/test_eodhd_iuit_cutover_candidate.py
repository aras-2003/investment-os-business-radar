"""The transfer must omit only IUIT from legacy selection and block duplicate days."""

import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import eodhd_iuit_cutover_candidate as candidate
from scripts.release_evidence import digest


class IuitCutoverCandidateTest(unittest.TestCase):
    def test_exact_legacy_derivative(self):
        old = "SELECT x " + candidate.LEGACY_ANCHOR + " ORDER BY due_at"
        with patch.object(candidate, "LEGACY_SHA", digest(old.encode())):
            new = candidate.legacy_successor(old)
            self.assertEqual(new.replace(candidate.LEGACY_EXCLUSION, candidate.LEGACY_ANCHOR), old)
            self.assertIn("IS DISTINCT FROM 'IUIT'", new)
            with self.assertRaises(ValueError):
                candidate.legacy_successor(old + " ")

    def test_duplicate_anchor_rejected(self):
        old = candidate.LEGACY_ANCHOR * 2
        with patch.object(candidate, "LEGACY_SHA", digest(old.encode())):
            with self.assertRaises(ValueError):
                candidate.legacy_successor(old)

    def test_plan_pinned_and_same_day_ticket_guard(self):
        sql = Path(
            "business-radar/control-plane/orchestration/eodhd_plan_iuit_slot_v1.sql"
        ).read_text()
        new = candidate.plan_successor(sql)
        self.assertIn("CREATE OR REPLACE FUNCTION", new)
        self.assertIn("eodhd_capture_transport_tickets_v1", new)
        self.assertIn("ticker='IUIT'", new)
        self.assertIn("(issued_at AT TIME ZONE 'UTC')::date", new)
        self.assertEqual(
            new.replace(candidate.TICKET_GUARD, "").replace(
                "CREATE OR REPLACE FUNCTION ", "CREATE FUNCTION ", 1
            ),
            sql,
        )
        with self.assertRaises(ValueError):
            candidate.plan_successor(sql + " ")
