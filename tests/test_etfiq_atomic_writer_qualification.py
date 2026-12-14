"""Reject expanded ETFIQ atomic writer profile scope."""

import copy
import unittest

from scripts.check_control_runtime import PROFILES, check_runtime, runtime_profile_valid


class EtfiqAtomicWriterQualificationTest(unittest.TestCase):
    def test_exact_profile(self):
        name = "bounded_etfiq_atomic_writer_v1"
        row = copy.deepcopy(PROFILES[name])
        row["test_profile"] = name
        row["status"] = "PILOT_NOT_CONNECTED"
        self.assertTrue(runtime_profile_valid(row))
        self.assertEqual(check_runtime("SELECT 1;", row), ["Bounded runtime digest mismatch"])
        for key, changed in (
            ("layer", "silver"),
            ("implementation", "public.untrusted"),
            ("status", "ACTIVE"),
            ("side_effects", ["append_observations"]),
            ("depends_on", []),
            ("test_sha256", "0" * 64),
            ("dependency_fixture_sha256", "0" * 64),
            ("resource_budget", {**row["resource_budget"], "network_calls": 1}),
            ("resource_budget", {**row["resource_budget"], "writes": 111}),
        ):
            with self.subTest(field=key):
                self.assertFalse(runtime_profile_valid({**row, key: changed}))
