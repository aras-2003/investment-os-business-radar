"""Pin the exact successor and reject unqualified fixture anchors."""

import unittest

from scripts.check_control_runtime import PROFILES, runtime_profile_valid
from scripts.release_evidence import digest

from scripts.treasury_tick_activation_candidate import (
    NEW,
    OLD,
    TICK,
    replace_once,
    source,
    successor,
)


class TreasuryTickActivationCandidateTests(unittest.TestCase):
    def test_exact_single_change(self):
        baseline = source(TICK)
        candidate = successor(baseline)
        self.assertEqual(candidate.replace(NEW, OLD, 1), baseline)
        self.assertEqual(candidate.count(NEW), 1)
        self.assertNotIn(OLD, candidate)

    def test_drift_rejected(self):
        with self.assertRaises(ValueError):
            successor(source(TICK) + "\n")
        for value in ("", "anchoranchor"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                replace_once(value, "anchor", "replacement")

    def test_exact_v5_runtime_profile(self):
        profile = PROFILES["bounded_control_tick_v5"]
        self.assertEqual(profile["sha256"], digest(successor(source(TICK)).encode()))
        contract = profile | {
            "status": "PILOT_NOT_CONNECTED",
            "test_profile": "bounded_control_tick_v5",
        }
        self.assertTrue(runtime_profile_valid(contract))
        self.assertFalse(runtime_profile_valid(contract | {"side_effects": ["dispatch"]}))
        self.assertFalse(runtime_profile_valid(contract | {"status": "ACTIVE"}))
