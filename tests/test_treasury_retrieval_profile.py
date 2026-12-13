"""Pin the narrow P07 runtime effect and reject scope expansion."""

import copy
import unittest

from scripts.check_control_runtime import PROFILES, runtime_profile_valid


class TreasuryRetrievalProfileTest(unittest.TestCase):
    def test_exact_profile_and_no_effect_expansion(self):
        row = copy.deepcopy(PROFILES["bounded_control_finalize_v3"])
        row["test_profile"] = "bounded_control_finalize_v3"
        row["status"] = "PILOT_NOT_CONNECTED"
        self.assertTrue(runtime_profile_valid(row))
        for key, changed in (
            ("implementation", "public.untrusted"),
            ("status", "ACTIVE"),
            ("side_effects", ["append_retrieval_event", "publish_canonical"]),
            ("depends_on", []),
            ("resource_budget", {**row["resource_budget"], "network_calls": 1}),
            ("resource_budget", {**row["resource_budget"], "writes": 4}),
        ):
            with self.subTest(key=key):
                self.assertFalse(runtime_profile_valid({**row, key: changed}))
