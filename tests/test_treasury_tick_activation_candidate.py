"""Pin the exact successor and reject unqualified fixture anchors."""

import unittest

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
