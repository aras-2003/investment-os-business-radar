"""Static non-deployable transport candidate and isolated fixture identities."""

import hashlib
import subprocess
import unittest
from pathlib import Path

from scripts.p01_direct_receipt_candidate import BRIDGE, SOURCE, direct
from scripts.p01_direct_receipt_rehearsal import build

ROOT = Path(__file__).resolve().parents[1]


class DirectTransportCandidateTest(unittest.TestCase):
    def test_exact_receipt_and_private_boundary(self):
        candidate = direct(SOURCE.read_text()) + BRIDGE
        self.assertEqual(
            hashlib.sha256((candidate + "\n").encode()).hexdigest(),
            "bee0a8707eacd98ec7abf5c6431e9b81ab0b13032c8ac5c748a679ecaaa691f5",
        )
        self.assertNotIn("net._http_response", candidate)
        self.assertIn("SECURITY DEFINER SET search_path=''", candidate)
        self.assertIn("current_setting('request.jwt.claims',true)", candidate)
        self.assertIn("TO service_role", candidate)
        with self.assertRaises(ValueError):
            direct(SOURCE.read_text() + "\n")

    def test_isolated_rehearsal(self):
        sql = build("p01d_c9d1b804")
        self.assertEqual(
            hashlib.sha256((sql + "\n").encode()).hexdigest(),
            "e42427684933a4760656506b2b389ddc52f3c15b38fc5a14d01bedcfeae0e9ec",
        )
        self.assertTrue(sql.startswith("BEGIN;"))
        self.assertTrue(sql.endswith("ROLLBACK;"))
        self.assertNotIn("CREATE SCHEMA vault;", sql)
        self.assertNotIn("CREATE SCHEMA investment_os_internal;", sql)
        with self.assertRaises(ValueError):
            build("public")

    def test_worker_digest_rejects_modified_source(self):
        result = subprocess.run(
            [
                "node",
                "--input-type=module",
                "-e",
                "import {overlay} from './scripts/p01_direct_transport_candidate.mjs';"
                "try {overlay('wrong'); process.exit(1)} catch {process.exit(0)}",
            ],
            cwd=ROOT,
            capture_output=True,
            check=False,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0)
