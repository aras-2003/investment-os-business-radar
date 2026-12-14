"""Qualify exact deadline candidates before and after registration."""

import hashlib
import json
import os
import unittest
from pathlib import Path

from scripts.check_control_runtime import runtime_profile_valid
from scripts.etfiq_deadline_profiles import DEADLINE_PROFILES

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / "tests/fixtures/p02_deadline_admission_candidate.json"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class DeadlineProfilesTest(unittest.TestCase):
    def test_exact_profiles_and_fixture_bytes(self):
        raw = CANDIDATE.read_bytes()
        self.assertEqual(
            digest(raw), "747b724f90db9c68e01872770e2288c60d193c952f3248c7ab1560a9094ca113"
        )
        self.assertEqual(len(DEADLINE_PROFILES), 6)
        for name, profile in DEADLINE_PROFILES.items():
            row = {**profile, "test_profile": name, "status": "PILOT_NOT_CONNECTED"}
            self.assertTrue(runtime_profile_valid(row))
            self.assertFalse(runtime_profile_valid({**row, "version": "99.0.0"}))
            for field in ("test", "dependency_fixture"):
                self.assertEqual(
                    digest((ROOT / profile[field]).read_bytes()), profile[field + "_sha256"]
                )

    @unittest.skipUnless(os.environ.get("PG_FORMAT"), "Pinned CI formatter required")
    def test_exact_candidate_static_gate(self):
        from scripts.check_control_runtime import check_runtime

        manifest = json.loads(CANDIDATE.read_bytes())
        rendered = [a["sql"] for a in manifest["additional_artifacts"]]
        for artifact in manifest["artifacts"]:
            source = (ROOT / artifact["path"]).read_text()
            self.assertEqual(digest(source.encode()), artifact["base_sha256"])
            for change in artifact["replacements"]:
                self.assertEqual(source.count(change["anchor"]), change["count"])
                source = source.replace(change["anchor"], change["replacement"])
            source = source.replace("CREATE FUNCTION ", "CREATE OR REPLACE FUNCTION ", 1)
            self.assertEqual(digest(source.encode()), artifact["candidate_sha256"])
            rendered.append(source)
        by_digest = {digest(sql.encode()): sql for sql in rendered}
        self.assertEqual(set(by_digest), {p["sha256"] for p in DEADLINE_PROFILES.values()})
        for name, profile in DEADLINE_PROFILES.items():
            row = {**profile, "test_profile": name, "status": "PILOT_NOT_CONNECTED"}
            sql = by_digest[profile["sha256"]]
            with self.subTest(profile=name):
                self.assertEqual(check_runtime(sql, row), [])
                self.assertTrue(check_runtime(sql + "\n", row))
