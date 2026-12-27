"""Synthetic tests for fail-closed P07 global manifest release."""

import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from scripts import deploy_p07_global_manifest as deploy
from scripts import p07_global_manifest_release as release
from scripts.release_evidence import digest

COMMIT = "a" * 40
PRIVATE = "b" * 40


class ReleaseTests(unittest.TestCase):
    def proof(self):
        return {
            "package": release.SCOPE,
            "status": "TEST_GLOBAL_RUNTIME_PASS_PROTECTED_CD_PENDING",
            "baseline": {
                "actual_prod_predecessor_count": 17,
                "actual_prod_baseline_match": True,
                "preexisting_evidence_tables": 0,
            },
            "tests": {
                "literal_forward_inverse_17": True,
                "table_protection_6": True,
                "rollback_clean": True,
                "provider_requests": 0,
                "prod_mutations": 0,
                "parallel_sessions_verified": True,
                "natural_runtime_verified": True,
                "production_size_performance_verified": True,
                "full_due_manifest_verified": False,
            },
            "concurrency": {
                "scope": "EXACT_IDLE_GUARD_REAL_OVERLAP",
                "holder_pid": 1,
                "contender_pid": 2,
                "other_holder_count": 1,
                "contender_acquired": False,
                "guard_rejection": "P07_MANIFEST_AFFECTED_BUSY",
                "post_release_guard": "IDLE_AFTER_RELEASE_PASS",
                "cleanup": {"admission_locks": 0},
            },
        }

    def artifact(self, proof=None):
        files = {
            name: ("SELECT '" + name + "';\n").encode() if name.endswith(".sql") else b"{}\n"
            for name in release.FILES
        }
        files["qualification.json"] = json.dumps(proof or self.proof()).encode()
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

    def test_incomplete_qualification_refused_even_when_digest_correct(self):
        proof = self.proof()
        proof["status"] = "TEST_COMPONENT_PASS_GLOBAL_RUNTIME_OPEN"
        proof["tests"]["natural_runtime_verified"] = False
        proof["tests"]["production_size_performance_verified"] = False
        files = self.artifact(proof)
        with patch.object(release, "CANDIDATE_SHA256", digest(files["manifest.json"])):
            with self.assertRaises(ValueError):
                release.prepare(PRIVATE, lambda _, name: files[name])

    def test_each_gate_required(self):
        for key in (
            "literal_forward_inverse_17",
            "table_protection_6",
            "rollback_clean",
            "parallel_sessions_verified",
            "natural_runtime_verified",
            "production_size_performance_verified",
        ):
            proof = self.proof()
            proof["tests"][key] = False
            with self.subTest(key=key), self.assertRaises(ValueError):
                release.validate_qualification(json.dumps(proof).encode())
        proof = self.proof()
        proof["concurrency"]["contender_pid"] = 1
        with self.assertRaises(ValueError):
            release.validate_qualification(json.dumps(proof).encode())

    def test_exact_package_transaction_order(self):
        files = self.artifact()
        with patch.object(release, "CANDIDATE_SHA256", digest(files["manifest.json"])):
            p = release.prepare(PRIVATE, lambda _, name: files[name])
        self.assertTrue(p.baseline.startswith("BEGIN READ ONLY;"))
        self.assertTrue(p.rehearsal.endswith("ROLLBACK;\n"))
        self.assertTrue(p.install.endswith("COMMIT;\n"))
        self.assertTrue(p.readback.startswith("BEGIN READ ONLY;"))
        self.assertLess(
            p.install.index("protected-idle.sql"), p.install.index("protected-preflight.sql")
        )
        self.assertLess(p.install.index("protected-preflight.sql"), p.install.index("forward.sql"))
        self.assertLess(p.install.index("forward.sql"), p.install.index("protected-verify.sql"))
        self.assertLess(
            p.rehearsal.index("inverse.sql"), p.rehearsal.index("protected-baseline.sql")
        )
        self.assertEqual(p.rehearsal.count("forward.sql"), 1)
        self.assertNotIn("inverse.sql", p.install)

    def test_explicit_authorization_and_no_scope_expansion(self):
        now = datetime.now(timezone.utc)
        evidence = {
            "scope": release.SCOPE,
            "commit": COMMIT,
            "candidate_sha256": release.CANDIDATE_SHA256,
            "private_commit": PRIVATE,
            "project_ref": "x" * 20,
            "global_manifest_install_allowed": True,
            "scheduler_change_allowed": False,
            "source_rights_change_allowed": False,
            "replay_allowed": False,
            "delivery_full_override_allowed": False,
            "reviewed_at": now.isoformat(),
            "reviews": {name: "TEST" for name in release.REVIEWS},
            "rulesets": {},
        }
        release.validate_evidence(evidence, COMMIT, release.CANDIDATE_SHA256, now)
        for key, value in (
            ("global_manifest_install_allowed", False),
            ("scheduler_change_allowed", True),
            ("source_rights_change_allowed", True),
            ("replay_allowed", True),
            ("delivery_full_override_allowed", True),
            ("reviewed_at", (now - timedelta(days=2)).isoformat()),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                release.validate_evidence(
                    dict(evidence, **{key: value}), COMMIT, release.CANDIDATE_SHA256, now
                )

    def test_tamper_and_embedded_commit_refused(self):
        files = self.artifact()
        files["forward.sql"] = b"COMMIT;"
        with patch.object(release, "CANDIDATE_SHA256", digest(files["manifest.json"])):
            with self.assertRaises(ValueError):
                release.prepare(PRIVATE, lambda _, name: files[name])
        manifest = json.loads(files["manifest.json"])
        manifest["files"]["forward.sql"] = digest(files["forward.sql"])
        files["manifest.json"] = json.dumps(manifest).encode()
        with patch.object(release, "CANDIDATE_SHA256", digest(files["manifest.json"])):
            with self.assertRaises(ValueError):
                release.prepare(PRIVATE, lambda _, name: files[name])

    def test_executor_rehearsal_failure_blocks_install(self):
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

    def test_executor_success_order(self):
        prepared = release.Prepared("baseline", "rehearsal", "install", "readback")
        seen = []
        with patch.object(deploy, "exact_main"), patch.object(deploy, "exact_private_main"):
            deploy.execute({}, prepared, COMMIT, PRIVATE, lambda _, sql: seen.append(sql))
        self.assertEqual(seen, ["baseline", "rehearsal", "baseline", "install", "readback"])
