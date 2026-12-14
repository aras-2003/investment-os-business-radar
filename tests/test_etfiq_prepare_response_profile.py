"""Exact ETFIQ transport adapter profile rejects drift."""

import copy
import unittest

from scripts.check_control_runtime import PROFILES, runtime_profile_valid


class EtfiqPrepareProfileTest(unittest.TestCase):
    def test_exact_scope(self):
        row = copy.deepcopy(PROFILES["bounded_etfiq_prepare_response_v1"])
        row.pop("sha256")
        row.update(test_profile="bounded_etfiq_prepare_response_v1", status="PILOT_NOT_CONNECTED")
        self.assertTrue(runtime_profile_valid(row))
        for field, value in (
            ("layer", "bronze"),
            ("side_effects", ["append_observations"]),
            ("status", "ACTIVE"),
            ("source", "other.sql"),
        ):
            changed = copy.deepcopy(row)
            changed[field] = value
            self.assertFalse(runtime_profile_valid(changed))
        row["resource_budget"]["network_calls"] = 1
        self.assertFalse(runtime_profile_valid(row))
