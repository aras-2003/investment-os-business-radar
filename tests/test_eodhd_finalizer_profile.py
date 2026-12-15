"""Exact EODHD finalizer profile; reject widened effects or artifact identity."""

import unittest

from scripts.check_control_runtime import PROFILES, runtime_profile_valid


class EodhdFinalizerProfileTest(unittest.TestCase):
    def test_exact_identity(self):
        expected = PROFILES["bounded_eodhd_finalizer_v1"]
        row = dict(
            expected, test_profile="bounded_eodhd_finalizer_v1", status="PILOT_NOT_CONNECTED"
        )
        self.assertTrue(runtime_profile_valid(row))
        for key, value in (
            ("id", "B.EODHD.OTHER.001"),
            ("layer", "silver"),
            ("side_effects", ["finalize_execution"]),
            ("depends_on", []),
            ("status", "ACTIVE"),
            ("test_sha256", "0" * 64),
            ("dependency_fixture_sha256", "0" * 64),
            ("resource_budget", dict(expected["resource_budget"], network_calls=1)),
        ):
            with self.subTest(key=key):
                self.assertFalse(runtime_profile_valid(dict(row, **{key: value})))
