"""Exact EODHD Silver verifier profile; no widened effects or artifact identity."""

import unittest

from scripts.check_control_runtime import PROFILES, runtime_profile_valid


class EodhdVerifyProfileTest(unittest.TestCase):
    def test_exact_identity(self):
        expected = PROFILES["bounded_eodhd_verify_current_v1"]
        row = dict(
            expected, test_profile="bounded_eodhd_verify_current_v1", status="PILOT_NOT_CONNECTED"
        )
        self.assertTrue(runtime_profile_valid(row))
        for key, value in (
            ("id", "S.EODHD.OTHER.001"),
            ("layer", "gold"),
            ("side_effects", ["append_observations"]),
            ("depends_on", ["C.EODHD.FINAL.001"]),
            ("status", "ACTIVE"),
            ("test_sha256", "0" * 64),
            ("dependency_fixture_sha256", "0" * 64),
            ("resource_budget", dict(expected["resource_budget"], network_calls=1)),
        ):
            with self.subTest(key=key):
                self.assertFalse(runtime_profile_valid(dict(row, **{key: value})))
