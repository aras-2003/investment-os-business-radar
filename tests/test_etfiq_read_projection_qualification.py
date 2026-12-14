"""Reject expanded ETFIQ audit and monitor projection profiles."""

import copy
import unittest

from scripts.check_control_runtime import PROFILES, check_runtime, runtime_profile_valid


class EtfiqReadProjectionQualificationTest(unittest.TestCase):
    def test_exact_profiles(self):
        for name in (
            "bounded_etfiq_batch_audit_v1",
            "bounded_etfiq_monitor_evidence_v1",
        ):
            row = copy.deepcopy(PROFILES[name])
            row["test_profile"] = name
            row["status"] = "PILOT_NOT_CONNECTED"
            self.assertTrue(runtime_profile_valid(row))
            self.assertEqual(check_runtime("SELECT 1;", row), ["Bounded runtime digest mismatch"])
            for key, changed in (
                ("implementation", "public.untrusted"),
                ("status", "ACTIVE"),
                ("side_effects", ["append_receipt"]),
                ("depends_on", []),
                ("test_sha256", "0" * 64),
                ("dependency_fixture_sha256", "0" * 64),
                ("resource_budget", {**row["resource_budget"], "network_calls": 1}),
                ("resource_budget", {**row["resource_budget"], "writes": 1}),
            ):
                with self.subTest(profile=name, field=key):
                    self.assertFalse(runtime_profile_valid({**row, key: changed}))
