"""Pin the draft adapter delta; no registry or deployment authority."""

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tests/fixtures/p02_family_isolation_candidate.json"


def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


class EtfiqFamilyIsolationCandidateTest(unittest.TestCase):
    def test_reversible_exact_delta(self):
        manifest = json.loads(MANIFEST.read_text())
        self.assertEqual(manifest["status"], "TEST_ONLY_CANDIDATE_NOT_ADMITTED")
        self.assertEqual(manifest["base_migration"], "BR-C-ETFIQ-PREPARE-02")
        original = (ROOT / manifest["path"]).read_text()
        self.assertEqual(digest(original), manifest["base_sha256"])
        candidate = original
        for change in manifest["replacements"]:
            self.assertEqual(candidate.count(change["anchor"]), change["count"])
            candidate = candidate.replace(change["anchor"], change["replacement"])
        self.assertEqual(digest(candidate), manifest["candidate_sha256"])
        self.assertEqual(candidate.count("br_silver_etfiq_project_v1("), 3)
        self.assertIn("rows:='[]'::jsonb;", candidate)
        self.assertIn("rows:=rows||flow_rows;", candidate)
        for change in reversed(manifest["replacements"]):
            self.assertEqual(candidate.count(change["replacement"]), change["count"])
            candidate = candidate.replace(change["replacement"], change["anchor"])
        self.assertEqual(candidate, original)

    def test_no_registry_or_release_admission(self):
        manifest = json.loads(MANIFEST.read_text())
        ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
        entries = ledger["migrations"]
        self.assertEqual(
            [row["sha256"] for row in entries if row["id"] == manifest["base_migration"]],
            [manifest["base_sha256"]],
        )
        self.assertNotIn(manifest["candidate_sha256"], {row["sha256"] for row in entries})

    def test_all_runtime_cases_are_required(self):
        from unittest.mock import patch

        from scripts.run_etfiq_batch_route import run_family_candidate

        ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
        with patch("scripts.run_etfiq_batch_route.subprocess.run") as execute:
            run_family_candidate(["synthetic-psql"], ledger, [b"SAVEPOINT etfiq_route_fixture;"])
        self.assertEqual(execute.call_count, 3)
        cases = (b"'fresh'", b"'stale_flow'", b"'invalid_price'")
        for call, case in zip(execute.call_args_list, cases, strict=True):
            sql = call.kwargs["input"]
            self.assertIn(b"case_kind text:=" + case + b";", sql)
            self.assertNotIn(b"__P02_CASE__", sql)
            self.assertIn(b"ROLLBACK TO SAVEPOINT etfiq_route_fixture;", sql)
            self.assertTrue(call.kwargs["check"])
