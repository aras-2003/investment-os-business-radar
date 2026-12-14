"""Transport failure qualification is exact and cannot publish fabricated data."""

import copy
import unittest

from scripts.check_control_runtime import PROFILES, check_runtime, runtime_profile_valid


class EtfiqFailureFinalizerQualificationTest(unittest.TestCase):
    def test_exact_profile(self):
        name = "bounded_etfiq_failure_finalizer_v1"
        row = copy.deepcopy(PROFILES[name])
        row.update(test_profile=name, status="PILOT_NOT_CONNECTED")
        self.assertTrue(runtime_profile_valid(row))
        self.assertEqual(check_runtime("SELECT 1;", row), ["Bounded runtime digest mismatch"])
        for field, value in (
            ("implementation", "public.untrusted"),
            ("status", "ACTIVE"),
            ("depends_on", []),
            ("side_effects", ["append_observations", "append_receipt", "finalize_execution"]),
            ("test_sha256", "0" * 64),
            ("resource_budget", {**row["resource_budget"], "network_calls": 1}),
            ("resource_budget", {**row["resource_budget"], "writes": 57}),
        ):
            with self.subTest(field=field):
                self.assertFalse(runtime_profile_valid({**row, field: value}))
