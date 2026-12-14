import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import etfiq_stage_release as stage
from scripts.deploy_etfiq_stage import execute
from scripts.release_evidence import digest
from scripts.release_packages import execute_package, require_package, verify_artifact
from scripts.resolve_package_release import resolve

COMMIT = "a" * 40
PRIVATE = "b" * 40


def checkout_read(_commit, path):
    return Path(path).read_bytes()


class EtfiqStageTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        self.evidence = {
            "scope": stage.SCOPE,
            "commit": COMMIT,
            "candidate_sha256": stage.CANDIDATE_SHA256,
            "private_commit": PRIVATE,
            "project_ref": "x" * 20,
            "activation_allowed": False,
            "stage_scope": "SCHEMA_RUNTIME_ONLY",
            "reviewed_at": self.now.isoformat(),
            "reviews": {key: "synthetic review" for key in stage.REVIEWS},
            "rulesets": {},
        }
        test = {
            key: "PASS"
            for key in (
                "forward",
                "independent_readback",
                "corrective",
                "reject_enabled_reservation",
                "reject_pending_dispatch",
                "predecessor_schema_fingerprints",
            )
        }
        test.update(
            result="PASS_FORWARD_VERIFY_NEGATIVE_CORRECTIVE",
            helper_absent_after_corrective=True,
            etfiq_columns_after_corrective=0,
            transaction_rollback_readback={"runtime_match": 28, "reservation": "D"},
        )
        self.files = {
            "forward.sql": b"SELECT 'forward';\n",
            "verification.sql": b"SELECT 'readback';\n",
            "rollback.sql": b"SELECT 'corrective';\n",
            "test-evidence.json": json.dumps(
                {"scope": "STAGING_ONLY_NO_ACTIVATION", "hosted_test": test}
            ).encode(),
        }

    def manifest(self):
        manifest = {
            "schema_version": 1,
            "package": stage.PACKAGE,
            "scope": "ETFIQ_DISABLED_STAGE_TEST_REHEARSED_V1",
            "files": {name: digest(raw) for name, raw in self.files.items()},
        }
        raw = json.dumps(manifest).encode()
        self.files["manifest.json"] = raw
        return digest(raw)

    def read(self, private, name):
        self.assertEqual(private, PRIVATE)
        return self.files[name]

    def test_exact_public_source_closure(self):
        self.assertEqual(stage.candidate_digest(COMMIT, checkout_read), stage.CANDIDATE_SHA256)

        def changed(commit, path):
            raw = checkout_read(commit, path)
            if path == stage.SOURCE_PIN:
                return raw + b" "
            return raw

        with self.assertRaisesRegex(ValueError, "pinned source set"):
            stage.candidate_digest(COMMIT, changed)

        def changed_sql(commit, path):
            raw = checkout_read(commit, path)
            return raw + b" " if path.endswith(".sql") else raw

        with self.assertRaisesRegex(ValueError, "source identity drift"):
            stage.candidate_digest(COMMIT, changed_sql)

    def test_evidence_no_activation_and_freshness(self):
        stage.validate_evidence(self.evidence, COMMIT, stage.CANDIDATE_SHA256, self.now)
        for changes in (
            {"activation_allowed": True},
            {"activation_allowed": 0},
            {"stage_scope": "ACTIVATION"},
            {"reviewed_at": "2026-12-01T00:00:00+00:00"},
            {"reviews": {}},
            {"private_commit": "not-a-sha"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                stage.validate_evidence(
                    self.evidence | changes, COMMIT, stage.CANDIDATE_SHA256, self.now
                )

    def test_pinned_artifact_only_and_never_automatic_corrective(self):
        pinned = self.manifest()
        with patch.object(stage, "CANDIDATE_SHA256", pinned):
            body, readback = stage.prepare(PRIVATE, self.read)
            self.assertIn("SELECT 'forward';", body)
            self.assertIn("SELECT 'readback';", body)
            self.assertIn("SELECT 'readback';", readback)
            self.assertNotIn("SELECT 'corrective';", body + readback)
            self.assertIn("price_sources_tick_v1()", body)
            self.assertTrue(readback.endswith("ROLLBACK;\n"))
            self.files["forward.sql"] += b"-- tampered"
            with self.assertRaisesRegex(ValueError, "artifact digest mismatch"):
                stage.prepare(PRIVATE, self.read)

    def test_reject_rehearsal_failure_even_if_digest_matches(self):
        evidence = json.loads(self.files["test-evidence.json"])
        evidence["hosted_test"]["reject_pending_dispatch"] = "FAIL"
        self.files["test-evidence.json"] = json.dumps(evidence).encode()
        pinned = self.manifest()
        with (
            patch.object(stage, "CANDIDATE_SHA256", pinned),
            self.assertRaisesRegex(ValueError, "rehearsal not qualified"),
        ):
            stage.prepare(PRIVATE, self.read)

    def test_exact_protected_dispatch_and_no_etfiq_activation(self):
        self.assertEqual(require_package(stage.PACKAGE), stage.PACKAGE)
        with self.assertRaises(ValueError):
            require_package("ETFIQ")
        with patch("scripts.etfiq_stage_release.verify", return_value=stage.CANDIDATE_SHA256):
            self.assertEqual(
                verify_artifact(stage.PACKAGE, "owner/repo", COMMIT, "1"),
                stage.CANDIDATE_SHA256,
            )
        with patch("scripts.deploy_etfiq_stage.main", return_value=0) as deploy:
            self.assertEqual(execute_package(stage.PACKAGE), 0)
            deploy.assert_called_once_with()
        with (
            patch("scripts.resolve_package_release.resolve_ci_run", return_value="1"),
            patch(
                "scripts.etfiq_stage_release.candidate_digest",
                return_value=stage.CANDIDATE_SHA256,
            ),
        ):
            self.assertEqual(
                resolve("owner/repo", COMMIT, stage.PACKAGE),
                ("1", "", stage.CANDIDATE_SHA256, ""),
            )

    def test_executor_rehearsal_then_commit_and_readback(self):
        run, before = Mock(), Mock()
        with (
            patch("scripts.deploy_etfiq_stage.exact_main") as main,
            patch("scripts.deploy_etfiq_stage.exact_private_main") as private,
        ):
            execute({}, "BEGIN;\n", "READBACK", COMMIT, PRIVATE, before, run)
        self.assertEqual(main.call_count, 2)
        self.assertEqual(private.call_count, 2)
        before.assert_called_once_with()
        self.assertEqual(
            [x.args[1] for x in run.call_args_list],
            ["BEGIN;\nROLLBACK;\n", "BEGIN;\nCOMMIT;\n", "READBACK"],
        )

    def test_failed_rehearsal_prevents_commit(self):
        run, before = Mock(side_effect=ValueError("drift")), Mock()
        with (
            patch("scripts.deploy_etfiq_stage.exact_main"),
            patch("scripts.deploy_etfiq_stage.exact_private_main"),
            self.assertRaises(ValueError),
        ):
            execute({}, "BEGIN;\n", "READBACK", COMMIT, PRIVATE, before, run)
        run.assert_called_once()
        before.assert_not_called()
