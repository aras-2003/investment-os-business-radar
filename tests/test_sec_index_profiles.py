"""Exact SEC index profile admission does not authorize transport or writes."""

import unittest

from scripts.check_control_runtime import PROFILES, check_runtime, runtime_profile_valid


class SecIndexProfilesTest(unittest.TestCase):
    def test_exact_profiles_and_negative_contracts(self):
        for profile in ("bounded_sec_index_decoder_v1", "bounded_sec_index_projection_v1"):
            expected = PROFILES[profile]
            row = dict(expected, test_profile=profile, status="PILOT_NOT_CONNECTED")
            with self.subTest(profile=profile):
                self.assertTrue(runtime_profile_valid(row))
                self.assertEqual(expected["resource_budget"]["relation_reads"], 0)
                for key, value in (
                    ("id", "B.SEC.OTHER.001"),
                    ("layer", "gold"),
                    ("source", "business-radar/bronze/sec/other.sql"),
                    ("depends_on", ["G.SEC.OTHER.001"]),
                    ("side_effects", ["write_facts"]),
                    ("status", "ACTIVE"),
                    ("test_sha256", "0" * 64),
                    ("resource_budget", dict(expected["resource_budget"], network_calls=1)),
                    ("resource_budget", dict(expected["resource_budget"], writes=1)),
                    ("resource_budget", dict(expected["resource_budget"], relation_reads=1)),
                ):
                    with self.subTest(key=key, value=value):
                        self.assertFalse(runtime_profile_valid(dict(row, **{key: value})))
                self.assertEqual(
                    check_runtime("SELECT 1;", row), ["Bounded runtime digest mismatch"]
                )
