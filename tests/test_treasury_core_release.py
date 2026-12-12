import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from scripts.deploy_treasury_core import main
from scripts.release_packages import execute_package, verify_artifact
from scripts.resolve_package_release import resolve
from scripts.treasury_core_release import REVIEWS, SCOPE, validate_evidence

COMMIT = "a" * 40
DIGEST = "b" * 64


class TreasuryCoreReleaseTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.evidence = {
            "scope": SCOPE,
            "commit": COMMIT,
            "candidate_sha256": DIGEST,
            "project_ref": "x" * 20,
            "test_catalog_sha256": "c" * 64,
            "reviewed_at": self.now.isoformat(),
            "reviews": {key: "synthetic fixture" for key in REVIEWS},
            "rulesets": {},
        }

    def test_exact_evidence(self):
        validate_evidence(self.evidence, COMMIT, DIGEST, self.now)
        for changes in (
            {"scope": "TREASURY_PRODUCTION_RELEASE_V1"},
            {"commit": "d" * 40},
            {"candidate_sha256": "d" * 64},
            {"test_catalog_sha256": "bad"},
            {"reviews": {}},
            {"reviewed_at": (self.now - timedelta(days=2)).isoformat()},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_evidence(self.evidence | changes, COMMIT, DIGEST, self.now)

    def test_public_candidate_only(self):
        with patch("scripts.treasury_core_release.verify", return_value=DIGEST) as verify:
            self.assertEqual(verify_artifact("TREASURY", "owner/repo", COMMIT, "1"), DIGEST)
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with (
            patch("scripts.resolve_package_release.resolve_ci_run", return_value="1"),
            patch("scripts.treasury_core_release.candidate_digest", return_value=DIGEST),
            patch("scripts.resolve_package_release.resolve_preflight") as legacy,
        ):
            self.assertEqual(resolve("owner/repo", COMMIT, "TREASURY"), ("1", "", DIGEST, ""))
            legacy.assert_not_called()

    def test_no_write_without_approval(self):
        with (
            patch.dict("os.environ", {"BR_RELEASE_PACKAGE": "TREASURY"}, clear=True),
            patch("scripts.deploy_treasury_core.protection_main", return_value=1) as gate,
            patch("scripts.deploy_treasury_core.psql") as sql,
        ):
            self.assertEqual(main(), 1)
            gate.assert_called_once_with(["--approved"])
            sql.assert_not_called()

    def test_dispatch(self):
        with patch("scripts.deploy_treasury_core.main", return_value=0) as execute:
            self.assertEqual(execute_package("TREASURY"), 0)
            execute.assert_called_once_with()
