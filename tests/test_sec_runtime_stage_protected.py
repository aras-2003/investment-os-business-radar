import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from scripts import sec_runtime_stage_release as stage
from scripts.deploy_sec_runtime_stage import STATUS, execute
from scripts.release_packages import execute_package, require_package, verify_artifact
from scripts.resolve_package_release import resolve
from scripts.sec_stage_release import RehearsalPlan

COMMIT = "a" * 40
PRIVATE = "b" * 40


class SecRuntimeStageProtectedTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        self.evidence = {
            "scope": stage.SCOPE,
            "commit": COMMIT,
            "candidate_sha256": stage.CANDIDATE_SHA256,
            "private_commit": PRIVATE,
            "project_ref": "tywxkbbrgjpiqzgzqqoy",
            "activation_allowed": False,
            "stage_scope": "RUNTIME_ONLY_DISABLED",
            "retention_byte_cap": 0,
            "transport_hold": True,
            "reviewed_at": self.now.isoformat(),
            "reviews": {key: "synthetic review" for key in stage.REVIEWS},
            "rulesets": {},
        }
        self.plan = RehearsalPlan(PRIVATE, stage.CANDIDATE_SHA256, "BEGIN;\n", "READBACK")

    def test_exact_disabled_runtime_evidence(self):
        stage.validate_evidence(self.evidence, COMMIT, stage.CANDIDATE_SHA256, self.now)
        for changes in (
            {"activation_allowed": True},
            {"activation_allowed": 0},
            {"transport_hold": False},
            {"transport_hold": 1},
            {"stage_scope": "RUNTIME"},
            {"retention_byte_cap": 1},
            {"retention_byte_cap": False},
            {"project_ref": "x" * 20},
            {"private_commit": "invalid"},
            {"reviews": {}},
            {"reviewed_at": "2026-12-01T00:00:00+00:00"},
            {"candidate_sha256": "c" * 64},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                stage.validate_evidence(
                    self.evidence | changes, COMMIT, stage.CANDIDATE_SHA256, self.now
                )

    def test_exact_dispatch_no_activation(self):
        self.assertEqual(require_package(stage.PACKAGE), stage.PACKAGE)
        with self.assertRaises(ValueError):
            require_package("SEC")
        with patch("scripts.sec_runtime_stage_release.verify", return_value=stage.CANDIDATE_SHA256):
            self.assertEqual(
                verify_artifact(stage.PACKAGE, "owner/repo", COMMIT, "1"),
                stage.CANDIDATE_SHA256,
            )
        with patch("scripts.deploy_sec_runtime_stage.main", return_value=0) as deploy:
            self.assertEqual(execute_package(stage.PACKAGE), 0)
            deploy.assert_called_once_with()
        with patch("scripts.resolve_package_release.resolve_ci_run", return_value="1"):
            self.assertEqual(
                resolve("owner/repo", COMMIT, stage.PACKAGE),
                ("1", "", stage.CANDIDATE_SHA256, ""),
            )

    def test_target_rehearsal_commit_readback(self):
        run, before = Mock(return_value=STATUS), Mock()
        with (
            patch("scripts.deploy_sec_runtime_stage.exact_main") as main,
            patch("scripts.deploy_sec_runtime_stage.exact_private_main") as private,
        ):
            execute({}, self.plan, COMMIT, before, run)
        self.assertEqual(main.call_count, 2)
        self.assertEqual(private.call_count, 2)
        before.assert_called_once_with()
        self.assertEqual(
            [x.args[1] for x in run.call_args_list],
            ["BEGIN;\nROLLBACK;\n", "BEGIN;\nCOMMIT;\n", "READBACK"],
        )

    def test_bad_target_receipt_prevents_commit(self):
        run, before = Mock(return_value=""), Mock()
        with (
            patch("scripts.deploy_sec_runtime_stage.exact_main"),
            patch("scripts.deploy_sec_runtime_stage.exact_private_main"),
            self.assertRaises(ValueError),
        ):
            execute({}, self.plan, COMMIT, before, run)
        run.assert_called_once()
        before.assert_not_called()

    def test_main_drift_after_rehearsal_prevents_commit(self):
        run, before = Mock(return_value=STATUS), Mock()
        with (
            patch(
                "scripts.deploy_sec_runtime_stage.exact_main",
                side_effect=[None, ValueError("drift")],
            ),
            patch("scripts.deploy_sec_runtime_stage.exact_private_main"),
            self.assertRaises(ValueError),
        ):
            execute({}, self.plan, COMMIT, before, run)
        run.assert_called_once()
        before.assert_not_called()

    def test_postcommit_failure_never_executes_corrective(self):
        run, before = Mock(side_effect=[STATUS, STATUS, ""]), Mock()
        with (
            patch("scripts.deploy_sec_runtime_stage.exact_main"),
            patch("scripts.deploy_sec_runtime_stage.exact_private_main"),
            self.assertRaises(ValueError),
        ):
            execute({}, self.plan, COMMIT, before, run)
        before.assert_called_once_with()
        self.assertEqual(run.call_count, 3)

    def test_owner_gate_denial_stops_executor(self):
        from scripts.deploy_sec_runtime_stage import main

        with (
            patch.dict("os.environ", {"BR_RELEASE_PACKAGE": stage.PACKAGE}, clear=True),
            patch("scripts.deploy_sec_runtime_stage.protection_main", return_value=1),
            patch("scripts.deploy_sec_runtime_stage.execute") as run,
        ):
            self.assertEqual(main(), 1)
        run.assert_not_called()
