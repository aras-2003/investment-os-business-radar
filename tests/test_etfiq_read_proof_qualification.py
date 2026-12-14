"""Reject any drift from the exact read-only ETFIQ proof contracts."""

import copy
import unittest

from scripts.check_control_runtime import PROFILES, runtime_profile_valid


class EtfiqReadProofQualificationTest(unittest.TestCase):
    def test_exact_profiles_and_no_expanded_effects(self):
        for name in (
            "bounded_etfiq_batch_scope_v1",
            "bounded_etfiq_page_transport_proof_v1",
        ):
            row = copy.deepcopy(PROFILES[name])
            row["test_profile"] = name
            row["status"] = "PILOT_NOT_CONNECTED"
            self.assertTrue(runtime_profile_valid(row))
            for key, changed in (
                ("implementation", "public.untrusted"),
                ("status", "ACTIVE"),
                ("side_effects", ["append_receipt"]),
                ("depends_on", []),
                ("test_sha256", "0" * 64),
                ("dependency_fixture_sha256", "0" * 64),
                ("resource_budget", {**row["resource_budget"], "network_calls": 1}),
                ("resource_budget", {**row["resource_budget"], "writes": 1}),
            ):
                with self.subTest(profile=name, field=key):
                    self.assertFalse(runtime_profile_valid({**row, key: changed}))
