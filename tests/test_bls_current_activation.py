import subprocess
import unittest

from scripts.bls_current_activation_candidate import (
    ARTIFACTS,
    NEW,
    SETTINGS,
    make_candidate,
    make_forward,
)
from scripts.bls_current_activation_release import PACKAGE, validate_readback
from scripts.release_evidence import read_commit_file


class BlsCurrentActivationTests(unittest.TestCase):
    def test_exact_repository_candidate(self):
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        rollback = make_candidate(commit)
        self.assertTrue(rollback.endswith("ROLLBACK;\n"))
        self.assertEqual(make_forward(commit), rollback.removesuffix("ROLLBACK;\n") + "COMMIT;\n")
        self.assertEqual(len(ARTIFACTS), 13)
        self.assertEqual(len(NEW), 11)
        self.assertNotIn("cron.schedule(", rollback)
        self.assertNotIn("PERFORM investment_os_internal.br_control_tick_v1()", rollback)
        self.assertNotIn("result:=investment_os_internal.br_control_tick_v1()", rollback)
        for key in SETTINGS:
            self.assertIn(f":'{key}'", rollback)

    def test_source_drift(self):
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()

        def modified(revision, path):
            raw = read_commit_file(revision, path)
            return raw + b"\n" if path == ARTIFACTS[0][1] else raw

        with self.assertRaises(ValueError):
            make_candidate(commit, modified)

    def test_readback_fail_closed(self):
        self.assertEqual(PACKAGE, "BLS_CURRENT_ACTIVATION")
        evidence = {
            "macro_html_tick_v1_after": "a",
            "bind_attempt_archive_identity_v1_after": "b",
            "runtime_health_v1_after": "c",
        }
        with self.assertRaises(ValueError):
            validate_readback({}, evidence)
