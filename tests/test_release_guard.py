import subprocess
import sys
import unittest
from pathlib import Path

from scripts.check_promotion import validate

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


class PromotionProvenanceTests(unittest.TestCase):
    def test_only_exact_main_manual_candidate_is_valid(self):
        sha = "a" * 40
        self.assertEqual(validate("workflow_dispatch", "refs/heads/main", sha, sha, sha), [])

    def test_branch_tag_pr_and_stale_candidates_are_blocked(self):
        sha = "a" * 40
        other = "b" * 40
        candidates = [
            ("workflow_dispatch", "refs/heads/feature", sha, sha, sha),
            ("workflow_dispatch", "refs/tags/v1", sha, sha, sha),
            ("pull_request", "refs/pull/1/merge", sha, sha, sha),
            ("push", "refs/heads/main", sha, sha, sha),
            ("workflow_dispatch", "refs/heads/main", sha, other, sha),
            ("workflow_dispatch", "refs/heads/main", sha, sha, other),
            ("workflow_dispatch", "refs/heads/main", sha, sha, ""),
            ("workflow_dispatch", "refs/heads/main", "bad", "bad", "bad"),
        ]
        for candidate in candidates:
            with self.subTest(candidate=candidate):
                self.assertTrue(validate(*candidate))
