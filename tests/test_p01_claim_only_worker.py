"""Static pin and drift rejection for the offline claim-only overlay."""

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/p01_qualify_claim_only_worker.mjs"


class ClaimOnlyWorkerTests(unittest.TestCase):
    def test_exact_predecessor_and_fixture(self):
        manifest = json.loads(
            (ROOT / "architecture/P01-EODHD-MODERN-CALLER-OVERLAY.json").read_text()
        )
        source = SCRIPT.read_text()
        for key in ("candidate_sha256", "helper_sha256", "fixture_sha256"):
            self.assertIn(manifest[key], source)
        self.assertIn("CLAIM_ONLY", source)
        self.assertIn("a6ae95d4f081775006da3e6329feb5f3e255c1ad629df731c7e6dd305c853a6d", source)

    def test_modified_private_input_rejected(self):
        result = subprocess.run(
            [
                "node",
                "--input-type=module",
                "-e",
                "import {restrictDispatch} from './scripts/p01_qualify_claim_only_worker.mjs';"
                "try {restrictDispatch('wrong'); process.exit(1)} catch {process.exit(0)}",
            ],
            cwd=ROOT,
            capture_output=True,
            check=False,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0)
