"""Exact EODHD bridge admission cannot accept partial or altered artifacts."""

import tempfile
import unittest
from pathlib import Path

from scripts.check_eodhd_bridge import ARTIFACTS, BRIDGE, PLAN, read_bundle, read_plan_bundle


class EodhdBridgeGateTest(unittest.TestCase):
    def test_absence_and_partial(self):
        self.assertEqual(read_bundle([]), {})
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            read_bundle([BRIDGE])

    def test_mutated_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ARTIFACTS:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                read_bundle(ARTIFACTS, root)

    def test_plan_partial(self):
        self.assertEqual(read_plan_bundle([]), {})
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            read_plan_bundle([PLAN])
