import hashlib
import json
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from scripts.deploy_dol_activation import execute
from scripts.dol_activation_release import (
    CANDIDATE_SHA256,
    FILES,
    PACKAGE,
    REVIEWS,
    SCOPE,
    prepare,
    validate_evidence,
)
from scripts.release_packages import execute_package, verify_artifact

SHA = "a" * 40
PROJECT = "x" * 20


def synthetic_artifact():
    files = {name: b"SELECT 1;\n" for name in FILES}
    files["test-evidence.json"] = json.dumps(
        {
            "latest_integrated_rehearsal": {
                "actual_test": "PASS",
                "positive_rollback": "PASS; fixture",
                "negative_rollback": "PASS; fixture",
                "calendar_gate": "PASS positive and negative regression",
                "schema_clone_test": "OLD_REJECTS_NEW_ACCEPTS_UNKNOWN_REJECTS_ROLLBACK_RESTORES",
            }
        }
    ).encode()
    files["prod-smoke-evidence.json"] = json.dumps(
        {
            "scope": "DOL_PROD_SIGNED_TRANSPORT_SMOKE",
            "project_ref": PROJECT,
            "status": "PASS",
            "http_status": 200,
            "vault_count": 3,
            "rows": 2,
            "signing_key_alignment": "VERIFIED_BY_HMAC",
            "capture_status": "CAPTURED_NOT_INGESTED",
            "sql_activation": False,
        }
    ).encode()
    files["manifest.json"] = json.dumps(
        {
            "schema_version": 1,
            "package": PACKAGE,
            "scope": "DOL_LOG_CONSTRAINT_REPAIR_QUALIFIED_V1",
            "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()},
        }
    ).encode()
    return files


class DolActivationTests(unittest.TestCase):
    def test_exact_package_routing(self):
        with patch("scripts.dol_activation_release.verify_main") as ci:
            self.assertEqual(verify_artifact(PACKAGE, "owner/repo", SHA, "1"), CANDIDATE_SHA256)
            ci.assert_called_once_with("owner/repo", SHA, "1")
        with patch("scripts.deploy_dol_activation.main", return_value=0) as run:
            self.assertEqual(execute_package(PACKAGE), 0)
            run.assert_called_once_with()

    def test_pinned_artifact_target_and_calendar_gate(self):
        files = synthetic_artifact()

        def read(private, name):
            self.assertEqual(private, SHA)
            return files[name]

        with self.assertRaises(ValueError):
            prepare(SHA, PROJECT, read)
        with patch(
            "scripts.dol_activation_release.CANDIDATE_SHA256",
            hashlib.sha256(files["manifest.json"]).hexdigest(),
        ):
            body, readback = prepare(SHA, PROJECT, read)
            self.assertTrue(body.startswith("BEGIN;\n"))
            self.assertIn("DOL_CRON_CHANGED", body)
            self.assertEqual(body.count("SELECT 1;"), 3)
            self.assertTrue(readback.startswith("BEGIN READ ONLY;"))
            self.assertTrue(readback.endswith("ROLLBACK;\n"))
            with self.assertRaises(ValueError):
                prepare(SHA, "y" * 20, read)
            files["activation_gate.sql"] = b"changed"
            with self.assertRaises(ValueError):
                prepare(SHA, PROJECT, read)

    def test_signed_prod_evidence_required(self):
        now = datetime.now(timezone.utc)
        record = {
            "scope": SCOPE,
            "commit": SHA,
            "candidate_sha256": CANDIDATE_SHA256,
            "private_commit": SHA,
            "project_ref": PROJECT,
            "signed_transport_status": "PASS",
            "activation_scope": "EXISTING_MACRO_CRON_ONLY",
            "reviewed_at": now.isoformat(),
            "reviews": dict.fromkeys(REVIEWS, "fixture"),
            "rulesets": {},
        }
        validate_evidence(record, SHA, CANDIDATE_SHA256, now)
        record["signed_transport_status"] = "FAIL"
        with self.assertRaises(ValueError):
            validate_evidence(record, SHA, CANDIDATE_SHA256, now)

    def test_execution_is_rehearsal_then_commit_then_readback(self):
        before_commit = Mock()
        run = Mock()
        with (
            patch("scripts.deploy_dol_activation.exact_main") as main,
            patch("scripts.deploy_dol_activation.exact_private_main") as private,
        ):
            execute({}, "BEGIN;\n", "READBACK", SHA, SHA, before_commit, run)
            self.assertEqual(main.call_count, 2)
            self.assertEqual(private.call_count, 2)
        self.assertEqual(
            [x.args[1] for x in run.call_args_list],
            ["BEGIN;\nROLLBACK;\n", "BEGIN;\nCOMMIT;\n", "READBACK"],
        )
        before_commit.assert_called_once_with()

    def test_rehearsal_failure_blocks_commit(self):
        before_commit = Mock()
        run = Mock(side_effect=ValueError("failed rehearsal"))
        with (
            patch("scripts.deploy_dol_activation.exact_main"),
            patch("scripts.deploy_dol_activation.exact_private_main"),
            self.assertRaises(ValueError),
        ):
            execute({}, "BEGIN;\n", "READBACK", SHA, SHA, before_commit, run)
        run.assert_called_once()
        before_commit.assert_not_called()
