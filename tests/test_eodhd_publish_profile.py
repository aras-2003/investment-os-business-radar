"""Pin the paired EODHD publication and result profiles."""

import unittest

from scripts.check_control_runtime import PROFILES, runtime_profile_valid


class EodhdPublishProfileTest(unittest.TestCase):
    def test_exact_identity(self):
        for name in ("bounded_eodhd_result_schema_v1", "bounded_eodhd_publish_event_v1"):
            expected = PROFILES[name]
            row = dict(expected, test_profile=name, status="PILOT_NOT_CONNECTED")
            self.assertTrue(runtime_profile_valid(row))
            for key, value in (
                ("layer", "silver"),
                ("depends_on", []),
                ("side_effects", ["unbounded_write"]),
                ("status", "ACTIVE"),
                ("test_sha256", "0" * 64),
                ("resource_budget", dict(expected["resource_budget"], network_calls=1)),
            ):
                with self.subTest(profile=name, key=key):
                    self.assertFalse(runtime_profile_valid(dict(row, **{key: value})))
