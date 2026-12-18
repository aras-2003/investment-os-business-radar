"""EODHD preflight-only package admission and exact private bundle verification."""

import json
import unittest
from pathlib import Path

from scripts.candidate_private_preflight import CANDIDATES, check_origin
from scripts.deploy_bls_cutover import PUBLIC
from scripts.eodhd_stage_candidate import build_bundle, verify_bundle
from scripts.release_packages import require_package

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "a" * 40
BASELINE = "b" * 64


def read(_commit, path):
    return (ROOT / path).read_bytes()


class EodhdCandidateTests(unittest.TestCase):
    def test_exact_bundle_only_rollback(self):
        files = build_bundle(COMMIT, BASELINE, read)
        self.assertRegex(verify_bundle(COMMIT, files, read), r"^[0-9a-f]{64}$")
        for name in ("forward.sql", "rollback.sql", "verification.sql"):
            self.assertTrue(files[name].endswith(b"ROLLBACK;\n"))
            self.assertNotIn(b"COMMIT;", files[name])
        self.assertIn(b"LOCK TABLE", files["forward.sql"])
        self.assertIn(b"BEGIN READ ONLY", files["rollback.sql"])
        self.assertFalse(json.loads(files["test-evidence.json"])["corrective_qualified"])

    def test_reject_sql_change_even_with_rehashed_manifest(self):
        files = build_bundle(COMMIT, BASELINE, read)
        files["forward.sql"] = files["forward.sql"].replace(b"ROLLBACK;", b"COMMIT;")
        from scripts.eodhd_stage_release import digest

        manifest = json.loads(files["manifest.json"])
        manifest["files"]["forward.sql"] = digest(files["forward.sql"])
        files["manifest.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
        with self.assertRaises(ValueError):
            verify_bundle(COMMIT, files, read)

    def test_protected_preflight_and_deploy_routes(self):
        package = "EODHD_STAGE"
        self.assertIn(package, CANDIDATES)
        self.assertEqual(require_package(package), package)
        env = {
            "GITHUB_SHA": COMMIT,
            "BR_RELEASE_PACKAGE": package,
            "GITHUB_REPOSITORY": PUBLIC,
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_ACTOR": PUBLIC.split("/")[0],
            "GITHUB_RUN_ATTEMPT": "1",
            "BR_RELEASE_MODE": "preflight",
        }
        self.assertEqual(check_origin(env), (COMMIT, package))
        for mode in ("verify", "deploy"):
            with self.assertRaises(ValueError):
                check_origin(dict(env, BR_RELEASE_MODE=mode))
        workflow = (ROOT / ".github/workflows/package-production.yml").read_text()
        self.assertIn("SEC_RUNTIME_STAGE, EODHD_STAGE]", workflow)
        self.assertIn("inputs.package == 'EODHD_STAGE'", workflow)
        deploy = workflow.split("  deploy-package:", 1)[1].split("  bls-private-preflight:", 1)[0]
        self.assertIn("environment: production", deploy)
        self.assertIn("needs: verify", deploy)
        self.assertIn("inputs.mode == 'deploy'", deploy)
