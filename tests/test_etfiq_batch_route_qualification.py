"""Pin route qualification to the exact source, fixtures and composed bounds."""

import copy
import unittest

from scripts.check_control_runtime import PROFILES, check_runtime, runtime_profile_valid


class EtfiqBatchRouteQualificationTest(unittest.TestCase):
    def test_exact_profile(self):
        name = "bounded_etfiq_batch_route_v1"
        row = copy.deepcopy(PROFILES[name])
        row.update(test_profile=name, status="PILOT_NOT_CONNECTED")
        self.assertTrue(runtime_profile_valid(row))
        self.assertEqual(check_runtime("SELECT 1;", row), ["Bounded runtime digest mismatch"])
        for field, value in (
            ("implementation", "public.untrusted"),
            ("status", "ACTIVE"),
            ("depends_on", []),
            ("side_effects", ["enqueue_execution"]),
            ("test_sha256", "0" * 64),
            ("dependency_fixture_sha256", "0" * 64),
            ("resource_budget", {**row["resource_budget"], "network_calls": 1}),
            ("resource_budget", {**row["resource_budget"], "writes": 515}),
        ):
            with self.subTest(field=field):
                self.assertFalse(runtime_profile_valid({**row, field: value}))
