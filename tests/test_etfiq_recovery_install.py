"""Synthetic verification of source identity and single-commit installation boundary."""

import json
import subprocess
import unittest
from unittest.mock import patch

from scripts import deploy_etfiq_recovery_install as deploy
from scripts import etfiq_recovery_install as install
from scripts import etfiq_recovery_rehearsal as rehearsal
from tests.test_etfiq_recovery_rehearsal import PRIVATE, PUBLIC, fixture, manifest, result


def witness():
    return {
        "scope": install.SCOPE,
        "rehearsal": {
            "run_id": 51492157565,
            "job_id": 159130614144,
            "public_commit": "889958d0332ce3455218480beba2c35ab4a21c8f",
            "manifest_sha256": rehearsal.CANDIDATE_SHA256,
            "elapsed_ms": 68217.999,
            "metrics": 18,
            "models": 10,
            "attempts": 61,
            "http_pending": 0,
            "owner_approval": "PASS",
            "independent_rollback_readback": "PASS",
        },
        "source_profile": {
            "helper_formatted_loc": 132,
            "writer_baseline_formatted_loc": 214,
            "writer_candidate_formatted_loc": 223,
            "limit": 200,
            "exception": "OWNER_APPROVED_EXACT_WRITER_ONLY_2026-12-24",
            "remediation": "SEPARATE_P02_FOLLOWUP",
        },
        "post_rehearsal_readback": "PASS_ORIGINAL_CATALOG_61_FAILED_ZERO_ATTEMPTS_ZERO_ARCHIVES",
        "commit_scope": "EXACT_TESTED_FORWARD_AND_REAL_JOB_ONLY",
        "activation_allowed": False,
        "scheduler_change_allowed": False,
    }


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.original = fixture()
        self.original["manifest.json"] = manifest(self.original)

    def prepare(self, change=None, tamper=None):
        with patch.object(
            rehearsal, "CANDIDATE_SHA256", rehearsal.digest(self.original["manifest.json"])
        ):
            data = witness()
            if change:
                data.update(change)
            files = {
                "witness.json": json.dumps(data).encode(),
                "postcommit.sql": b"SELECT 'postcommit';",
            }
            raw = json.dumps(
                {
                    "schema_version": 1,
                    "package": install.PACKAGE,
                    "scope": install.SCOPE,
                    "rehearsal_manifest_sha256": rehearsal.CANDIDATE_SHA256,
                    "files": {name: install.digest(value) for name, value in files.items()},
                }
            ).encode()
            files["manifest.json"] = raw
            if tamper:
                files.update(tamper)
            with patch.object(install, "CANDIDATE_SHA256", install.digest(raw)):
                prepared = install.prepare(
                    PRIVATE, lambda _, name: files[name], lambda _, name: self.original[name]
                )
                previous = rehearsal.prepare(PRIVATE, lambda _, name: self.original[name])
                return prepared, previous

    def test_exact_transaction_boundary(self):
        prepared, previous = self.prepare()
        self.assertEqual(
            prepared.install, previous.real_job.removesuffix("ROLLBACK;\n") + "COMMIT;\n"
        )
        self.assertEqual(prepared.install.count("COMMIT;"), 1)
        self.assertNotIn("ROLLBACK;", prepared.install)
        self.assertTrue(prepared.postcommit.startswith("BEGIN READ ONLY;"))
        self.assertTrue(prepared.postcommit.endswith("ROLLBACK;\n"))
        self.assertEqual(prepared.baseline, previous.readback)

    def test_tamper_and_unapproved_activation_fail_closed(self):
        for change, tamper in (
            ({"activation_allowed": True}, None),
            (None, {"postcommit.sql": b"COMMIT;"}),
        ):
            with self.subTest(change=change, tamper=tamper), self.assertRaises(ValueError):
                self.prepare(change, tamper)

    @patch.object(deploy, "exact_main")
    @patch.object(deploy, "exact_private_main")
    def test_success_and_independent_readback(self, private_main, public_main):
        prepared, _ = self.prepare()
        calls = []

        def run(_, sql):
            calls.append(sql)
            return json.dumps(result()) if sql == prepared.install else ""

        self.assertEqual(deploy.execute({}, prepared, PUBLIC, PRIVATE, run), 90000)
        self.assertEqual(calls, [prepared.baseline, prepared.install, prepared.postcommit])
        self.assertEqual(private_main.call_count, 2)
        self.assertEqual(public_main.call_count, 2)

    @patch.object(deploy, "exact_main")
    @patch.object(deploy, "exact_private_main")
    def test_ambiguous_commit_never_retries(self, _private, _public):
        prepared, _ = self.prepare()
        calls = []

        def run(_, sql):
            calls.append(sql)
            if sql == prepared.install:
                raise subprocess.TimeoutExpired("psql", 120)
            return ""

        with self.assertRaises(subprocess.TimeoutExpired):
            deploy.execute({}, prepared, PUBLIC, PRIVATE, run)
        self.assertEqual(calls, [prepared.baseline, prepared.install, prepared.postcommit])

    @patch.object(deploy, "exact_main")
    @patch.object(deploy, "exact_private_main")
    def test_rollback_reconciles_original_without_retry(self, _private, _public):
        prepared, _ = self.prepare()
        calls = []

        def run(_, sql):
            calls.append(sql)
            if sql == prepared.install or sql == prepared.postcommit:
                raise subprocess.CalledProcessError(1, "psql")
            return ""

        with self.assertRaises(subprocess.CalledProcessError):
            deploy.execute({}, prepared, PUBLIC, PRIVATE, run)
        self.assertEqual(
            calls, [prepared.baseline, prepared.install, prepared.postcommit, prepared.baseline]
        )

    @patch.object(deploy, "exact_main")
    @patch.object(deploy, "exact_private_main")
    def test_baseline_failure_prevents_write(self, _private, _public):
        prepared, _ = self.prepare()
        calls = []

        def run(_, sql):
            calls.append(sql)
            raise subprocess.CalledProcessError(1, "psql")

        with self.assertRaises(subprocess.CalledProcessError):
            deploy.execute({}, prepared, PUBLIC, PRIVATE, run)
        self.assertEqual(calls, [prepared.baseline])
