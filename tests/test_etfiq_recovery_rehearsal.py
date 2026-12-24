"""Synthetic tests for the strictly rollback-only ETFIQ recovery package."""

import json
import subprocess
import unittest
from unittest.mock import patch

from scripts import deploy_etfiq_recovery_rehearsal as deploy
from scripts import etfiq_recovery_rehearsal as release

PRIVATE = "a" * 40
PUBLIC = "b" * 40


def fixture():
    evidence = {
        "scope": release.SCOPE,
        "gates": {
            "regression": "PASS",
            "same_candidate_concurrency": "PASS",
            "forward_inverse": "PASS",
            "synthetic_full_job": "PASS",
            "read_only_real_inputs": "PASS",
            "production_rehearsal": "REQUIRED_IN_PROTECTED_RUN",
            "production_install": "NOT_AUTHORIZED",
            "source_profile": "OPEN_FOR_INSTALL",
        },
        "synthetic_full_job": {"result": "PASS_FULL_LEGACY_PRICE_JOB_SYNTHETIC_INPUTS"},
        "read_only_preconditions": {"result": "PASS_READ_ONLY_REAL_REHEARSAL_PRECONDITIONS"},
        "cleanup": {"attempts": 0, "archives": 0, "http_pending": 0},
        "specialized_source": {
            "canonical_helper_loc": 132,
            "installation_source_profile": "OPEN; legacy writer debt explicitly baselined; no installation authorization",
        },
    }
    files = {name: b"SELECT 'synthetic';" for name in release.FILES}
    files["forward.sql"] = b"BEGIN;\nSELECT 'forward';\nCOMMIT;\n"
    files["rollback.sql"] = b"BEGIN;\nSELECT 'inverse';\nCOMMIT;\n"
    files["test-evidence.json"] = json.dumps(evidence).encode()
    return files


def manifest(files):
    return json.dumps(
        {
            "schema_version": 1,
            "package": release.PACKAGE,
            "scope": release.SCOPE,
            "files": {name: release.digest(raw) for name, raw in files.items()},
        }
    ).encode()


def result():
    return {
        "result": "PASS_FULL_LEGACY_PRICE_JOB_REAL_CANONICAL_INPUTS",
        "elapsed_ms": 90000,
        "metrics": 18,
        "models": 10,
        "occurrence_attempts": 61,
        "http_pending": 0,
    }


class RehearsalTests(unittest.TestCase):
    def setUp(self):
        self.files = fixture()

    def prepare(self):
        raw = manifest(self.files)
        self.files["manifest.json"] = raw
        with patch.object(release, "CANDIDATE_SHA256", release.digest(raw)):
            return release.prepare(PRIVATE, lambda _, name: self.files[name])

    def test_strictly_rollback_only(self):
        prepared = self.prepare()
        for sql in prepared:
            self.assertTrue(sql.endswith("ROLLBACK;\n"))
            self.assertNotIn("COMMIT;", sql)
        self.assertIn("SELECT 'inverse';", prepared.inverse)
        self.assertNotIn("SELECT 'inverse';", prepared.real_job)
        self.assertNotIn("SELECT 'forward';", prepared.readback)

    def test_wrong_digest(self):
        raw = manifest(self.files)
        self.files["manifest.json"] = raw
        with patch.object(release, "CANDIDATE_SHA256", "0" * 64):
            with self.assertRaises(ValueError):
                release.prepare(PRIVATE, lambda _, name: self.files[name])

    def test_tampered_file(self):
        raw = manifest(self.files)
        self.files["manifest.json"] = raw
        self.files["forward.sql"] += b"--changed"
        with patch.object(release, "CANDIDATE_SHA256", release.digest(raw)):
            with self.assertRaises(ValueError):
                release.prepare(PRIVATE, lambda _, name: self.files[name])

    def test_inner_commit_blocked(self):
        self.files["protected-real-job-rehearsal.sql"] = b"COMMIT;\nSELECT 1;"
        with self.assertRaises(ValueError):
            self.prepare()

    def test_psql_metacommand_blocked(self):
        self.files["verification.sql"] = b"\\i unexpected.sql"
        with self.assertRaises(ValueError):
            self.prepare()

    def test_install_authority_rejected(self):
        evidence = json.loads(self.files["test-evidence.json"])
        evidence["gates"]["production_install"] = "AUTHORIZED"
        self.files["test-evidence.json"] = json.dumps(evidence).encode()
        with self.assertRaises(ValueError):
            self.prepare()

    def test_real_measurement_required(self):
        data = result()
        data["result"] = "PASS_FULL_LEGACY_PRICE_JOB_SYNTHETIC_INPUTS"
        with self.assertRaises(ValueError):
            release.validate_result(json.dumps(data))

    def test_real_budget_and_counts(self):
        self.assertEqual(release.validate_result(json.dumps(result())), 90000)
        for key, value in (
            ("elapsed_ms", 115000),
            ("occurrence_attempts", 60),
            ("http_pending", 1),
        ):
            with self.subTest(key=key):
                data = result()
                data[key] = value
                with self.assertRaises(ValueError):
                    release.validate_result(json.dumps(data))

    @patch.object(deploy, "exact_main")
    @patch.object(deploy, "exact_private_main")
    def test_executor_only_rolls_back(self, private_main, public_main):
        prepared = self.prepare()
        calls = []

        def run(_, sql):
            calls.append(sql)
            return json.dumps(result()) if sql == prepared.real_job else ""

        self.assertEqual(deploy.execute({}, prepared, PUBLIC, PRIVATE, run), 90000)
        self.assertEqual(
            calls, [prepared.inverse, prepared.readback, prepared.real_job, prepared.readback]
        )
        self.assertEqual(public_main.call_count, 2)
        self.assertEqual(private_main.call_count, 2)

    @patch.object(deploy, "exact_main")
    @patch.object(deploy, "exact_private_main")
    def test_failure_checks_rollback_and_never_retries(self, _private, _public):
        prepared = self.prepare()
        calls = []

        def run(_, sql):
            calls.append(sql)
            if sql == prepared.real_job:
                raise subprocess.TimeoutExpired("psql", 120)
            return ""

        with self.assertRaises(subprocess.TimeoutExpired):
            deploy.execute({}, prepared, PUBLIC, PRIVATE, run)
        self.assertEqual(
            calls, [prepared.inverse, prepared.readback, prepared.real_job, prepared.readback]
        )


if __name__ == "__main__":
    unittest.main()
