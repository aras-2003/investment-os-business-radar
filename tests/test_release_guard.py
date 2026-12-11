import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReleaseGuardTests(unittest.TestCase):
    def test_release_fails_closed(self):
        result = subprocess.run(
            [sys.executable, "scripts/check_quality.py", "--release"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn(
            "RELEASE BLOCKED: executable production evidence gates not implemented", result.stdout
        )
