"""Reject expanded ETFIQ terminal failure attempt profiles."""

import copy
import unittest

from scripts.check_control_runtime import PROFILES, check_runtime, runtime_profile_valid


class EtfiqFailureAttemptQualificationTest(unittest.TestCase):
    def test_exact_profile(self):
        name = "bounded_etfiq_failure_attempt_v1"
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
            ("resource_budget", {**row["resource_budget"], "writes": 2}),
        ):
            with self.subTest(field=key):
                self.assertFalse(runtime_profile_valid({**row, key: changed}))

    def test_split_profiles_preserve_budgets_and_reject_expansion(self):
        for name, writes in (
            ("bounded_etfiq_attempt_due_guard_v1", 0),
            ("bounded_etfiq_failure_attempt_v2", 1),
        ):
            row = copy.deepcopy(PROFILES[name])
            row["test_profile"] = name
            row["status"] = "PILOT_NOT_CONNECTED"
            self.assertTrue(runtime_profile_valid(row))
            self.assertEqual(row["resource_budget"]["max_formatted_loc"], 100)
            self.assertEqual(row["resource_budget"]["writes"], writes)
            for key, changed in (
                ("status", "ACTIVE"),
                ("implementation", "public.untrusted"),
                ("side_effects", ["append_receipt"]),
                ("test_sha256", "0" * 64),
                ("resource_budget", {**row["resource_budget"], "network_calls": 1}),
                ("resource_budget", {**row["resource_budget"], "writes": writes + 1}),
                ("resource_budget", {**row["resource_budget"], "max_formatted_loc": 101}),
            ):
                with self.subTest(profile=name, field=key):
                    self.assertFalse(runtime_profile_valid({**row, key: changed}))
