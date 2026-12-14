import json
import unittest
from unittest.mock import patch

from scripts.release_packages import execute_package, unwrap_evidence, verify_artifact

COMMIT = "a" * 40
DIGEST = "b" * 64


class PackageReleaseTests(unittest.TestCase):
    def setUp(self):
        self.document = {
            "schema_version": 1,
            "package": "NBP",
            "evidence": {
                "scope": "NBP_PRODUCTION_RELEASE_V1",
                "commit": COMMIT,
                "candidate_sha256": DIGEST,
            },
        }

    def check(self, package="NBP", commit=COMMIT, candidate=DIGEST):
        return unwrap_evidence(json.dumps(self.document), package, commit, candidate)

    def test_exact_envelope(self):
        self.assertEqual(self.check(), self.document["evidence"])

    def test_wrong_package_commit_digest(self):
        for package, commit, digest in (
            ("BLS", COMMIT, DIGEST),
            ("NBP", "c" * 40, DIGEST),
            ("NBP", COMMIT, "d" * 64),
        ):
            with self.subTest(package=package, commit=commit, digest=digest):
                with self.assertRaises(ValueError):
                    self.check(package, commit, digest)

    def test_unadmitted_package_and_path_injection(self):
        for package in ("BEA", "FED", "../scripts/deploy_nbp_cutover"):
            with self.subTest(package=package):
                with self.assertRaises(ValueError):
                    verify_artifact(package, "owner/repo", COMMIT, "1")
                with self.assertRaises(ValueError):
                    execute_package(package)

    def test_shared_adapter_dispatch(self):
        with patch("scripts.verify_nbp_cutover.verify", return_value=DIGEST) as verify:
            self.assertEqual(verify_artifact("NBP", "owner/repo", COMMIT, "1"), DIGEST)
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_nbp_cutover.main", return_value=0) as execute:
            self.assertEqual(execute_package("NBP"), 0)
            execute.assert_called_once_with()

    def test_nbp_daily_core_protected_dispatch(self):
        with patch("scripts.nbp_daily_core_release.verify", return_value=DIGEST) as verify:
            self.assertEqual(verify_artifact("NBP_DAILY_CORE", "owner/repo", COMMIT, "1"), DIGEST)
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_nbp_daily_core.main", return_value=0) as execute:
            self.assertEqual(execute_package("NBP_DAILY_CORE"), 0)
            execute.assert_called_once_with()

    def test_nbp_daily_activation_protected_dispatch(self):
        with patch("scripts.nbp_daily_activation_release.verify", return_value=DIGEST) as verify:
            self.assertEqual(
                verify_artifact("NBP_DAILY_ACTIVATION", "owner/repo", COMMIT, "1"), DIGEST
            )
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_nbp_daily_activation.main", return_value=0) as execute:
            self.assertEqual(execute_package("NBP_DAILY_ACTIVATION"), 0)
            execute.assert_called_once_with()

    def test_bls_current_activation_protected_dispatch(self):
        with patch("scripts.bls_current_activation_release.verify", return_value=DIGEST) as verify:
            self.assertEqual(
                verify_artifact("BLS_CURRENT_ACTIVATION", "owner/repo", COMMIT, "1"), DIGEST
            )
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_bls_current_activation.main", return_value=0) as execute:
            self.assertEqual(execute_package("BLS_CURRENT_ACTIVATION"), 0)
            execute.assert_called_once_with()

    def test_treasury_smoke_protected_dispatch(self):
        with patch("scripts.treasury_smoke_release.verify", return_value=DIGEST) as verify:
            self.assertEqual(verify_artifact("TREASURY_SMOKE", "owner/repo", COMMIT, "1"), DIGEST)
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_treasury_smoke.main", return_value=0) as execute:
            self.assertEqual(execute_package("TREASURY_SMOKE"), 0)
            execute.assert_called_once_with()

    def test_treasury_warsaw_protected_dispatch(self):
        package = "TREASURY_WARSAW_ACTIVATION"
        with patch("scripts.treasury_warsaw_release.verify", return_value=DIGEST) as verify:
            self.assertEqual(verify_artifact(package, "owner/repo", COMMIT, "1"), DIGEST)
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_treasury_warsaw.main", return_value=0) as execute:
            self.assertEqual(execute_package(package), 0)
            execute.assert_called_once_with()

    def test_dol_history_protected_dispatch(self):
        package = "DOL_HISTORY"
        with patch("scripts.dol_history_release_inputs.verify", return_value=DIGEST) as verify:
            self.assertEqual(verify_artifact(package, "owner/repo", COMMIT, "1"), DIGEST)
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_dol_history.main", return_value=0) as execute:
            self.assertEqual(execute_package(package), 0)
            execute.assert_called_once_with()
        self.document["package"] = package
        self.document["evidence"]["scope"] = "DOL_HISTORY_PRODUCTION_RELEASE_V1"
        self.assertEqual(self.check(package), self.document["evidence"])
        self.document["evidence"]["scope"] = "DOL_SQL_ACTIVATION_PRODUCTION_RELEASE_V1"
        with self.assertRaises(ValueError):
            self.check(package)

    def test_dol_history_exact_main_resolver(self):
        from scripts.resolve_package_release import resolve

        with (
            patch("scripts.resolve_package_release.resolve_ci_run", return_value="1"),
            patch(
                "scripts.dol_history_release_inputs.candidate_digest", return_value=DIGEST
            ) as digest,
        ):
            self.assertEqual(resolve("owner/repo", COMMIT, "DOL_HISTORY"), ("1", "", DIGEST, ""))
            digest.assert_called_once_with(COMMIT)

    def test_bls_public_verify_does_not_claim_private_artifact(self):
        with patch("scripts.release_evidence.verify_main") as verify:
            self.assertIsNone(verify_artifact("BLS", "owner/repo", COMMIT, "1"))
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_bls_cutover.main", return_value=0) as execute:
            self.assertEqual(execute_package("BLS"), 0)
            execute.assert_called_once_with()

    def test_schema_version_and_scope(self):
        self.document["schema_version"] = True
        with self.assertRaises(ValueError):
            self.check()
        self.document["schema_version"] = 1
        self.document["evidence"]["scope"] = "BLS_PRODUCTION_RELEASE_V1"
        with self.assertRaises(ValueError):
            self.check()
