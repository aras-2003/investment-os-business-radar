"""Small synthetic fixtures for protected DR04 artifact and executor."""

import json
import unittest
from unittest.mock import patch

from scripts import deploy_etfiq_dr04_parser as deploy
from scripts import etfiq_dr04_parser_release as release
from scripts.release_evidence import digest

COMMIT = "a" * 40
PRIVATE = "b" * 40


class ReleaseTests(unittest.TestCase):
    def artifact(self):
        files = {
            name: b"SELECT 1;\n" if name.endswith(".sql") else b"{}\n" for name in release.FILES
        }
        files["manifest.json"] = json.dumps(
            {
                "schema_version": 1,
                "package": release.PACKAGE,
                "scope": release.SCOPE,
                "files": {name: digest(raw) for name, raw in files.items()},
            }
        ).encode()
        return files

    def test_exact_package_and_transactions(self):
        files = self.artifact()
        with patch.object(release, "CANDIDATE_SHA256", digest(files["manifest.json"])):
            result = release.prepare(PRIVATE, lambda _, name: files[name])
        self.assertTrue(result.rehearsal.endswith("ROLLBACK;\n"))
        self.assertTrue(result.install.endswith("COMMIT;\n"))
        self.assertTrue(result.baseline.startswith("BEGIN READ ONLY;"))
        self.assertTrue(result.readback.startswith("BEGIN READ ONLY;"))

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
