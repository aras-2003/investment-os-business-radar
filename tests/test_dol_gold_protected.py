"""Protected DOL Gold renderer and explicit package routing regressions."""

import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from scripts import deploy_dol_gold as deploy
from scripts import dol_gold_release as release
from scripts.build_private_release_envelope import build
from scripts.release_packages import execute_package, unwrap_evidence, verify_artifact
from scripts.resolve_package_release import resolve

COMMIT = "a" * 40
DIGEST = "b" * 64
ROOT = Path(__file__).resolve().parents[1]


def read(_commit, path):
    return (ROOT / path).read_bytes()


class DolGoldProtectedTest(unittest.TestCase):
    def evidence(self):
        stamp = datetime.now(timezone.utc)
        return {
            "scope": release.SCOPE,
            "commit": COMMIT,
            "candidate_sha256": DIGEST,
            "project_ref": "x" * 20,
            "bronze_catalog_sha256": "c" * 64,
            "silver_catalog_sha256": "d" * 64,
            "history_sha256": "e" * 64,
            "as_of": stamp.isoformat(),
            "reviewed_at": stamp.isoformat(),
            "reviews": dict.fromkeys(release.REVIEWS, "synthetic review"),
            "rulesets": {},
        }

    def test_exact_render_and_rollback(self):
        forward = release.make_forward(COMMIT, read)
        rollback = release.make_forward(COMMIT, read, rollback=True)
        self.assertEqual(forward.removesuffix("COMMIT;\n") + "ROLLBACK;\n", rollback)
        self.assertIn(release.source(COMMIT, read), forward)
        self.assertIn("DOL_GOLD_BASELINE_DRIFT", forward)
        self.assertIn("DOL_GOLD_PARITY", forward)
        self.assertIn("EXCEPT ALL", forward)
        self.assertNotIn("CREATE FUNCTION", release.make_readback(COMMIT, read))
        self.assertEqual(
            release.candidate_digest(COMMIT, read), release.candidate_digest(COMMIT, read)
        )
        self.assertNotIn("cron.", forward)

    def test_reject_modified_artifact_and_fixture(self):
        item = release.PROFILES[release.PROFILE]
        for path in (item["source"], item["test"]):
            with self.subTest(path=path):

                def tampered(commit, name):
                    return read(commit, name) + (b"\n" if name == path else b"")

                with self.assertRaises(ValueError):
                    release.source(COMMIT, tampered)

    def test_evidence_scope_freshness_and_digest(self):
        evidence = self.evidence()
        now = datetime.now(timezone.utc)
        release.validate_evidence(evidence, COMMIT, DIGEST, now)
        for key, value in (
            ("scope", "DOL_HISTORY_PRODUCTION_RELEASE_V1"),
            ("candidate_sha256", "f" * 64),
            ("history_sha256", "not-a-hash"),
            ("as_of", (now + timedelta(days=1)).isoformat()),
            ("reviewed_at", (now - timedelta(days=2)).isoformat()),
            ("reviews", {}),
            ("rulesets", "invalid review"),
        ):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    release.validate_evidence(dict(evidence, **{key: value}), COMMIT, DIGEST, now)

    def test_executor_rejects_residual_after_rehearsal(self):
        env = {
            "BR_RELEASE_PACKAGE": release.PACKAGE,
            "GITHUB_SHA": COMMIT,
            "CANDIDATE_SHA256": DIGEST,
            "BR_RELEASE_EVIDENCE": build(release.PACKAGE, self.evidence(), COMMIT, DIGEST),
            "BR_PROD_DB_CA": "synthetic certificate",
        }
        with (
            patch.dict("os.environ", env, clear=True),
            patch.object(deploy, "protection_main", return_value=0),
            patch.object(deploy, "candidate_digest", return_value=DIGEST),
            patch.object(deploy, "database_env", return_value={}),
            patch.object(deploy, "exact_main"),
            patch.object(deploy, "make_forward", return_value="ROLLBACK;") as forward,
            patch.object(deploy, "psql", side_effect=["", "f"]) as sql,
            patch.object(deploy, "make_readback") as readback,
        ):
            self.assertEqual(deploy.main(), 1)
            forward.assert_called_once_with(COMMIT, rollback=True)
            self.assertEqual(sql.call_count, 2)
            readback.assert_not_called()

    def test_package_dispatch_and_identity(self):
        package = release.PACKAGE
        with patch("scripts.dol_gold_release.verify", return_value=DIGEST) as verify:
            self.assertEqual(verify_artifact(package, "owner/repo", COMMIT, "1"), DIGEST)
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_dol_gold.main", return_value=0) as execute:
            self.assertEqual(execute_package(package), 0)
            execute.assert_called_once_with()
        with (
            patch("scripts.resolve_package_release.resolve_ci_run", return_value="1"),
            patch("scripts.dol_gold_release.candidate_digest", return_value=DIGEST),
        ):
            self.assertEqual(resolve("owner/repo", COMMIT, package), ("1", "", DIGEST, ""))
        raw = build(package, self.evidence(), COMMIT, DIGEST)
        self.assertEqual(unwrap_evidence(raw, package, COMMIT, DIGEST)["scope"], release.SCOPE)
        altered = json.loads(raw)
        altered["evidence"]["scope"] = "DOL_HISTORY_PRODUCTION_RELEASE_V1"
        with self.assertRaises(ValueError):
            unwrap_evidence(json.dumps(altered), package, COMMIT, DIGEST)


if __name__ == "__main__":
    unittest.main()
