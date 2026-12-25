"""Small synthetic fixtures for protected P07 artifact and executor."""

import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from scripts import deploy_p07_archive_fault_isolation as deploy
from scripts import p07_archive_fault_isolation_release as release
from scripts.release_evidence import digest

COMMIT = "a" * 40
PRIVATE = "b" * 40


class ReleaseTests(unittest.TestCase):
    def artifact(self):
        files = {
            name: b"SELECT 1;\n" if name.endswith(".sql") else b"{}\n" for name in release.FILES
        }
        files["qualification.json"] = json.dumps(
            {
                "package": release.SCOPE,
                "status": "TEST_ACTUAL_NAME_DDL_AND_COMPONENTS_QUALIFIED_PROTECTED_CD_PENDING",
                "prod_write_count": 0,
                "tests": {
                    "source_finalizer": 4,
                    "identical_repeat": 4,
                    "bound_failure_attempts": 3,
                    "injected_failure_paths": 8,
                    "attempt_caps": 2,
                    "actual_name_forward_inverse": 5,
                    "definition_compile": 5,
                    "gold_archive_created": 0,
                    "inverse_after_settlement_rejected": True,
                    "rollback_cleanup": {
                        "occurrences": 0,
                        "receipts": 0,
                        "mock_http": 0,
                        "attempts": 0,
                        "active_cron": 0,
                    },
                },
            }
        ).encode()
        files["manifest.json"] = json.dumps(
            {
                "schema_version": 1,
                "package": release.PACKAGE,
                "scope": release.SCOPE,
                "status": "CANDIDATE_NOT_AUTHORIZED",
                "files": {name: digest(raw) for name, raw in files.items()},
            }
        ).encode()
        return files

    def test_evidence_requires_scope_and_fresh_explicit_authorization(self):
        now = datetime.now(timezone.utc)
        evidence = {
            "scope": release.SCOPE,
            "commit": COMMIT,
            "candidate_sha256": release.CANDIDATE_SHA256,
            "private_commit": PRIVATE,
            "project_ref": "x" * 20,
            "source_finalization_install_allowed": True,
            "scheduler_change_allowed": False,
            "source_rights_change_allowed": False,
            "replay_allowed": False,
            "reviewed_at": now.isoformat(),
            "reviews": {name: "TEST" for name in release.REVIEWS},
            "rulesets": {},
        }
        release.validate_evidence(evidence, COMMIT, release.CANDIDATE_SHA256, now)
        for key, value in (
            ("source_finalization_install_allowed", False),
            ("scheduler_change_allowed", True),
            ("source_rights_change_allowed", True),
            ("replay_allowed", True),
            ("reviewed_at", (now - timedelta(days=2)).isoformat()),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                release.validate_evidence(
                    dict(evidence, **{key: value}), COMMIT, release.CANDIDATE_SHA256, now
                )

    def test_exact_package_and_transactions(self):
        files = self.artifact()
        with patch.object(release, "CANDIDATE_SHA256", digest(files["manifest.json"])):
            result = release.prepare(PRIVATE, lambda _, name: files[name])
        self.assertTrue(result.rehearsal.endswith("ROLLBACK;\n"))
        self.assertTrue(result.install.endswith("COMMIT;\n"))
        self.assertTrue(result.baseline.startswith("BEGIN READ ONLY;"))
        self.assertTrue(result.readback.startswith("BEGIN READ ONLY;"))

    def test_unqualified_inverse_rejected(self):
        files = self.artifact()
        proof = json.loads(files["qualification.json"])
        proof["tests"]["inverse_after_settlement_rejected"] = False
        with self.assertRaises(ValueError):
            release.validate_qualification(json.dumps(proof).encode())

    def test_tampered_file_rejected(self):
        files = self.artifact()
        files["forward.sql"] = b"SELECT 2;"
        with patch.object(release, "CANDIDATE_SHA256", digest(files["manifest.json"])):
            with self.assertRaises(ValueError):
                release.prepare(PRIVATE, lambda _, name: files[name])

    def test_transaction_in_fragment_rejected(self):
        files = self.artifact()
        files["forward.sql"] = b"COMMIT;"
        manifest = json.loads(files["manifest.json"])
        manifest["files"]["forward.sql"] = digest(files["forward.sql"])
        files["manifest.json"] = json.dumps(manifest).encode()
        with patch.object(release, "CANDIDATE_SHA256", digest(files["manifest.json"])):
            with self.assertRaises(ValueError):
                release.prepare(PRIVATE, lambda _, name: files[name])

    def test_executor_checks_rehearsal_then_commit_and_readback(self):
        prepared = release.Prepared("baseline", "rehearsal", "install", "readback")
        seen = []
        with patch.object(deploy, "exact_main"), patch.object(deploy, "exact_private_main"):
            deploy.execute({}, prepared, COMMIT, PRIVATE, lambda _, sql: seen.append(sql))
        self.assertEqual(seen, ["baseline", "rehearsal", "baseline", "install", "readback"])

    def test_rehearsal_error_blocks_install(self):
        prepared = release.Prepared("baseline", "rehearsal", "install", "readback")
        seen = []

        def run(_, sql):
            seen.append(sql)
            if sql == "rehearsal":
                raise ValueError("test")

        with patch.object(deploy, "exact_main"), patch.object(deploy, "exact_private_main"):
            with self.assertRaises(ValueError):
                deploy.execute({}, prepared, COMMIT, PRIVATE, run)
        self.assertEqual(seen, ["baseline", "rehearsal", "baseline"])
