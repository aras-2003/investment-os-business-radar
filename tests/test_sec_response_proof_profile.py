"""Exact response-proof admission is not transport authorization."""

import unittest

from scripts.check_control_runtime import PROFILES, check_runtime, runtime_profile_valid


class SecResponseProofProfileTest(unittest.TestCase):
    def test_exact_profile_and_negative_contracts(self):
        profile = "bounded_sec_response_proof_v1"
        expected = PROFILES[profile]
        row = dict(expected, test_profile=profile, status="PILOT_NOT_CONNECTED")
        self.assertTrue(runtime_profile_valid(row))
        for key, value in (
            ("id", "B.SEC.OTHER.001"),
            ("layer", "silver"),
            ("source", "business-radar/bronze/sec/other.sql"),
            ("depends_on", ["B.SEC.DECODE.001"]),
            ("side_effects", ["append_capture"]),
            ("status", "ACTIVE"),
            ("test_sha256", "0" * 64),
            ("resource_budget", dict(expected["resource_budget"], network_calls=1)),
            ("resource_budget", dict(expected["resource_budget"], writes=1)),
            ("resource_budget", dict(expected["resource_budget"], relation_reads=1)),
        ):
            with self.subTest(key=key):
                self.assertFalse(runtime_profile_valid(dict(row, **{key: value})))
        self.assertEqual(check_runtime("SELECT 1;", row), ["Bounded runtime digest mismatch"])
