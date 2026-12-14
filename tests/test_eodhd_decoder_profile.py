"""Narrow EODHD decoder profile admission; no generic parser authority."""

import unittest

from scripts.check_control_runtime import PROFILES, runtime_profile_valid


class EodhdDecoderProfileTest(unittest.TestCase):
    def test_exact_identity(self):
        expected = PROFILES["bounded_eodhd_close_decoder_v1"]
        row = dict(
            expected, test_profile="bounded_eodhd_close_decoder_v1", status="PILOT_NOT_CONNECTED"
        )
        self.assertTrue(runtime_profile_valid(row))
        for key, value in (
            ("id", "S.EODHD.DECODE.001"),
            ("layer", "silver"),
            ("source", "business-radar/bronze/market-data/eodhd/other.sql"),
            ("depends_on", ["S.EODHD.OTHER.001"]),
            ("side_effects", ["write_facts"]),
            ("status", "ACTIVE"),
            ("test_sha256", "0" * 64),
            ("resource_budget", dict(expected["resource_budget"], network_calls=1)),
        ):
            with self.subTest(key=key):
                self.assertFalse(runtime_profile_valid(dict(row, **{key: value})))
