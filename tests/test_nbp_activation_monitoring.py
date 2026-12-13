"""Pure compatibility patch checks, independent of private runtime source definitions."""

import unittest

from scripts.nbp_activation_monitoring import (
    FETCH_ANCHOR,
    FETCH_PATCH,
    PENDING_ANCHOR,
    PENDING_PATCH,
    SOURCE_ANCHOR,
    SOURCE_PATCH,
    patch_monitoring,
)

HEALTH = (
    "CREATE OR REPLACE FUNCTION radar_runtime.runtime_health_v1()\n"
    "AS $function$\n"
    + SOURCE_ANCHOR
    + "\n"
    + FETCH_ANCHOR
    + "\nOTHER_SOURCES_UNCHANGED\n$function$"
)
REPORT = (
    "CREATE OR REPLACE FUNCTION radar_runtime.record_report_slot_v1()\n"
    "AS $function$\n" + PENDING_ANCHOR + "\nOTHER_ARCHIVE_LOGIC_UNCHANGED\n$function$"
)


class ActivationMonitoringTests(unittest.TestCase):
    def test_patch_is_exact_and_reversible(self):
        health, report = patch_monitoring(HEALTH, REPORT)
        self.assertIn("business-radar-control-plane", health)
        self.assertIn("transport_kind='DIRECT_PAIR'", health)
        self.assertIn("state='REQUESTED'", report)
        self.assertEqual(
            health.replace(SOURCE_PATCH, SOURCE_ANCHOR).replace(FETCH_PATCH, FETCH_ANCHOR),
            HEALTH,
        )
        self.assertEqual(report.replace(PENDING_PATCH, PENDING_ANCHOR), REPORT)

    def test_missing_ambiguous_and_replay_rejected(self):
        for health, report in (
            (HEALTH.replace(SOURCE_ANCHOR, ""), REPORT),
            (HEALTH + FETCH_ANCHOR, REPORT),
            (HEALTH, REPORT.replace(PENDING_ANCHOR, "")),
            patch_monitoring(HEALTH, REPORT),
            (HEALTH.replace("AS $function$", "SECURITY DEFINER AS $function$"), REPORT),
        ):
            with self.subTest(health=health, report=report), self.assertRaises(ValueError):
                patch_monitoring(health, report)
