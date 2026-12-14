"""Reject expanded ETFIQ event-binding profile scope."""

import copy
import unittest

from scripts.check_control_runtime import PROFILES, check_runtime, runtime_profile_valid


class EtfiqEventBindQualificationTest(unittest.TestCase):
    def test_exact_profile(self):
        name = "bounded_etfiq_bind_event_v1"
        row = copy.deepcopy(PROFILES[name])
        row["test_profile"] = name
        row["status"] = "PILOT_NOT_CONNECTED"
        self.assertTrue(runtime_profile_valid(row))
        self.assertEqual(row["id"], "C.ETFIQ.EVENTBIND.001")
        self.assertEqual(row["layer"], "control-plane")
        self.assertEqual(
            row["source"], "business-radar/control-plane/audit/bind_etfiq_event_v1.sql"
        )
        self.assertEqual(check_runtime("SELECT 1;", row), ["Bounded runtime digest mismatch"])
        for key, changed in (
            ("id", "S.ETFIQ.EVENTBIND.001"),
            ("layer", "silver"),
            ("source", "business-radar/silver/etfiq/bind_event_v1.sql"),
            ("implementation", "public.untrusted"),
            ("status", "ACTIVE"),
            ("side_effects", ["append_receipt"]),
            ("depends_on", []),
            ("test_sha256", "0" * 64),
            ("resource_budget", {**row["resource_budget"], "network_calls": 1}),
            ("resource_budget", {**row["resource_budget"], "writes": 1}),
        ):
            with self.subTest(field=key):
                self.assertFalse(runtime_profile_valid({**row, key: changed}))
