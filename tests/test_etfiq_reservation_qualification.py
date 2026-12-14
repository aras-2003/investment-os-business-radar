"""Reject expanded ETFIQ dispatch reservation profiles."""

import copy
import unittest

from scripts.check_control_runtime import PROFILES, check_runtime, runtime_profile_valid


class EtfiqReservationQualificationTest(unittest.TestCase):
    def test_exact_profile(self):
        name = "bounded_etfiq_reservation_v1"
        row = copy.deepcopy(PROFILES[name])
        row.update(test_profile=name, status="PILOT_NOT_CONNECTED")
        self.assertTrue(runtime_profile_valid(row))
        self.assertEqual(check_runtime("SELECT 1;", row), ["Bounded runtime digest mismatch"])
        for field, value in (
            ("implementation", "public.untrusted"),
            ("status", "ACTIVE"),
            ("depends_on", []),
            ("side_effects", ["enqueue_execution", "reserve_execution"]),
            ("test_sha256", "0" * 64),
            ("dependency_fixture_sha256", "0" * 64),
            ("resource_budget", {**row["resource_budget"], "network_calls": 1}),
            ("resource_budget", {**row["resource_budget"], "writes": 5}),
        ):
            with self.subTest(field=field):
                self.assertFalse(runtime_profile_valid({**row, field: value}))
