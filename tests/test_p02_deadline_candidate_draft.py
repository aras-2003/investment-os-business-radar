"""Draft-only qualification of exact ETFIQ deadline corrective bytes."""

import hashlib
import json
import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "architecture/P02-ETFIQ-DEADLINE-PATCH-REV2-DRAFT.json"
PIN = "3133f0ccbcdf0ecd3e9ef88f08f5a7cb948806ff"


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


class DeadlineCandidateTest(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("PG_FORMAT"), "Pinned CI formatter required")
    def test_exact_candidate_structure(self):
        from scripts.check_plpgsql import format_function, inspect_function

        raw = MANIFEST.read_bytes()
        blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        self.assertEqual(blob, PIN)
        manifest = json.loads(raw)
        ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
        self.assertEqual(len(manifest["artifacts"]), 5)
        for artifact in manifest["artifacts"]:
            with self.subTest(process=artifact["process"]):
                source = (ROOT / artifact["path"]).read_text()
                self.assertEqual(sha256(source), artifact["base_sha256"])
                baseline, = [
                    row for row in ledger["migrations"] if row["id"] == artifact["base_migration"]
                ]
                self.assertEqual(baseline["sha256"], artifact["base_sha256"])
                candidate = source
                for replacement in artifact["replacements"]:
                    self.assertEqual(
                        candidate.count(replacement["anchor"]), replacement["count"]
                    )
                    candidate = candidate.replace(replacement["anchor"], replacement["replacement"])
                candidate = candidate.replace("CREATE FUNCTION ", "CREATE OR REPLACE FUNCTION ", 1)
                self.assertEqual(sha256(candidate), artifact["candidate_sha256"])
                metrics = inspect_function(candidate)
                self.assertLessEqual(metrics["nesting"], 3)
                self.assertEqual(metrics["dynamic_statements"], 0)
                for name, sql in (("baseline", source), ("candidate", candidate)):
                    formatted = format_function(sql)
                    self.assertEqual(inspect_function(sql), inspect_function(formatted))
                    loc = sum(bool(line.strip()) for line in formatted.splitlines())
                    print(
                        f"P02 {artifact['process']} {name}: "
                        f"formatted_loc={loc}, nesting={inspect_function(sql)['nesting']}"
                    )
                # Report formatted debt independently; no new profile has been admitted.
                limit = baseline["contract"]["resource_budget"]["max_formatted_loc"]
                self.assertLessEqual(sum(bool(line.strip()) for line in candidate.splitlines()), limit)
