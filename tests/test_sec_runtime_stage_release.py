import json
import unittest
from unittest.mock import patch

from scripts import sec_runtime_stage_release as stage
from scripts.release_evidence import digest
from scripts.release_packages import require_package

PRIVATE = "a" * 40


class SecRuntimeStageReleaseTests(unittest.TestCase):
    def setUp(self):
        self.files = {
            "forward.sql": b"-- candidate\nBEGIN;\nSELECT 'forward';\nCOMMIT;\n",
            "rollback.sql": b"SELECT 'corrective';\n",
            "verification.sql": b"SELECT 'verify';\n",
            "test-evidence.json": json.dumps(
                {
                    "status": "CANDIDATE_NOT_DEPLOYABLE",
                    "results": sorted(stage.REQUIRED_RESULTS),
                    "limitations": ["synthetic only"],
                }
            ).encode(),
        }

    def pin(self):
        self.files["manifest.json"] = json.dumps(
            {
                "schema_version": 1,
                "package": "SEC_RUNTIME_STAGE",
                "scope": "SEC_DISABLED_RUNTIME_STAGE_CANDIDATE_V1",
                "files": {
                    name: digest(raw) for name, raw in self.files.items() if name != "manifest.json"
                },
            }
        ).encode()
        return digest(self.files["manifest.json"])

    def read(self, package, private, name):
        self.assertEqual(package, "SEC_RUNTIME_STAGE")
        self.assertEqual(private, PRIVATE)
        return self.files[name]

    def test_exact_forward_verification_and_rollback_only(self):
        with patch.object(stage, "CANDIDATE_SHA256", self.pin()):
            plan = stage.prepare(PRIVATE, self.read)
        sql = plan.rehearsal()
        self.assertEqual(sql.count("BEGIN;"), 1)
        self.assertNotIn("COMMIT;", sql)
        self.assertTrue(sql.endswith("ROLLBACK;\n"))
        self.assertLess(sql.index("SELECT 'forward'"), sql.index("SELECT 'verify'"))
        self.assertIn("P03_CRON_DRIFT", sql)
        self.assertNotIn("corrective", sql + plan.readback)
        self.assertNotIn("forward", plan.readback)
        self.assertTrue(plan.readback.endswith("ROLLBACK;\n"))
        self.assertEqual(require_package("SEC_RUNTIME_STAGE"), "SEC_RUNTIME_STAGE")

    def test_changed_artifact_rejected(self):
        with patch.object(stage, "CANDIDATE_SHA256", self.pin()):
            self.files["forward.sql"] += b"-- drift"
            with self.assertRaises(ValueError):
                stage.prepare(PRIVATE, self.read)

    def test_manifest_digest_pinned(self):
        self.pin()
        with self.assertRaisesRegex(ValueError, "identity drift"):
            stage.prepare(PRIVATE, self.read)

    def test_internal_transaction_and_meta_command_rejected(self):
        for raw in (
            b"BEGIN;\nCOMMIT;\nSELECT 1;\nCOMMIT;\n",
            b"BEGIN;\n\\i other.sql\nCOMMIT;\n",
            b"SELECT 1;\nBEGIN;\nSELECT 2;\nCOMMIT;\n",
        ):
            with self.subTest(raw=raw):
                self.files["forward.sql"] = raw
                with (
                    patch.object(stage, "CANDIDATE_SHA256", self.pin()),
                    self.assertRaises(ValueError),
                ):
                    stage.prepare(PRIVATE, self.read)

    def test_verification_cannot_commit(self):
        self.files["verification.sql"] = b"COMMIT;\n"
        with (
            patch.object(stage, "CANDIDATE_SHA256", self.pin()),
            self.assertRaises(ValueError),
        ):
            stage.prepare(PRIVATE, self.read)

    def test_missing_rehearsal_evidence_rejected(self):
        self.files["test-evidence.json"] = b'{"status":"CANDIDATE_NOT_DEPLOYABLE"}'
        with (
            patch.object(stage, "CANDIDATE_SHA256", self.pin()),
            self.assertRaisesRegex(ValueError, "evidence mismatch"),
        ):
            stage.prepare(PRIVATE, self.read)
