"""Pin the registered TEST-only adapter delta; no deployment authority."""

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

    def test_exact_test_only_registry_and_predecessor(self):
        manifest = json.loads(MANIFEST.read_text())
        ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
        entries = ledger["migrations"]
        self.assertEqual(
            [row["sha256"] for row in entries if row["id"] == manifest["base_migration"]],
            [manifest["base_sha256"]],
        )
        (entry,) = [row for row in entries if row["id"] == "BR-C-ETFIQ-PREPARE-03"]
        self.assertEqual(entry["status"], "TEST_ONLY")
        from scripts.run_etfiq_batch_route import (
            format_family_registration,
            registered_family_candidate,
            render_family_candidate,
        )

        candidate = render_family_candidate(ledger)
        self.assertEqual(digest(candidate), manifest["candidate_sha256"])
        self.assertEqual(entry["sha256"], digest(format_family_registration(candidate)))
        self.assertEqual(entry["contract"]["status"], "PILOT_NOT_CONNECTED")

        self.assertEqual(registered_family_candidate(ledger), (ROOT / entry["path"]).read_bytes())
        ledger["migrations"].remove(entry)
        with self.assertRaisesRegex(ValueError, "Missing or duplicate"):
            registered_family_candidate(ledger)

    def test_all_runtime_cases_are_required(self):
        from unittest.mock import patch

        from scripts.run_etfiq_batch_route import registered_family_candidate, run_family_candidate
        from scripts.run_etfiq_prepare_response import remap

        ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
        with patch("scripts.run_etfiq_batch_route.subprocess.run") as execute:
            run_family_candidate(["synthetic-psql"], ledger, [b"SAVEPOINT etfiq_route_fixture;"])
        self.assertEqual(execute.call_count, 3)

        exact = remap(registered_family_candidate(ledger))
        cases = (b"'fresh'", b"'stale_flow'", b"'invalid_price'")
        for call, case in zip(execute.call_args_list, cases, strict=True):
            sql = call.kwargs["input"]
            self.assertIn(exact, sql)
            self.assertIn(b"case_kind text:=" + case + b";", sql)
            self.assertNotIn(b"__P02_CASE__", sql)
            self.assertIn(b"ROLLBACK TO SAVEPOINT etfiq_route_fixture;", sql)
            self.assertTrue(call.kwargs["check"])

    def test_registered_runtime_and_v2_regression_have_separate_paths(self):
        from unittest.mock import patch

        from scripts.check_control_runtime import PROFILES
        from scripts.run_etfiq_batch_route import registered_family_candidate, run
        from scripts.run_etfiq_prepare_response import remap

        ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
        profile = PROFILES["bounded_etfiq_batch_route_v1"]
        successor = PROFILES["bounded_etfiq_batch_finalizer_v2"]
        exact = remap(registered_family_candidate(ledger))
        with patch("scripts.run_etfiq_batch_route.subprocess.run") as execute:
            run(["synthetic-psql"], ledger, profile, successor)
            self.assertEqual(execute.call_count, 1)
            self.assertNotIn(exact, execute.call_args.kwargs["input"])
        with patch("scripts.run_etfiq_batch_route.subprocess.run") as execute:
            run(["synthetic-psql"], ledger, profile, successor, family_only=True)
            self.assertEqual(execute.call_count, 25)
            self.assertTrue(all(exact in call.kwargs["input"] for call in execute.call_args_list))

    def test_null_percent_candidate_baseline_and_successor_are_isolated(self):
        from unittest.mock import patch

        from scripts.run_etfiq_batch_route import (
            registered_attempt_split,
            render_null_percent_candidate,
            run_null_percent_candidate,
        )
        from scripts.run_etfiq_prepare_response import remap

        ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
        candidate = render_null_percent_candidate(ledger)
        self.assertEqual(
            hashlib.sha256(candidate).hexdigest(),
            "138f4aa08b7de33c2461b83e08865ee9f47ee9ffb077bbc9c62b440195617371",
        )
        self.assertEqual(candidate.count(b"PERCENT_NOT_PUBLISHED"), 1)
        with patch("scripts.run_etfiq_batch_route.subprocess.run") as execute:
            run_null_percent_candidate(
                ["synthetic-psql"], ledger, [b"SAVEPOINT etfiq_route_fixture;"]
            )
        self.assertEqual(execute.call_count, 3)
        old, fixed, split = [call.kwargs["input"] for call in execute.call_args_list]
        self.assertIn(b"fixed boolean:=false;", old)
        self.assertIn(b"fixed boolean:=true;", fixed)
        self.assertNotIn(remap(candidate), old)
        self.assertIn(remap(candidate), fixed)
        guard, successor = registered_attempt_split(ledger)
        self.assertIn(b"fixed boolean:=true;", split)
        self.assertIn(remap(guard), split)
        self.assertIn(remap(successor), split)
        self.assertNotIn(remap(guard), old + fixed)
        self.assertNotIn(remap(candidate), split)
        for sql in (old, fixed, split):
            self.assertIn(b"ROLLBACK TO SAVEPOINT etfiq_route_fixture;", sql)
            self.assertNotIn(b"__P02_FIXED__", sql)

    def test_registered_attempt_pair_requires_exact_append_only_closure(self):
        from copy import deepcopy

        from scripts.check_control_runtime import PROFILES, runtime_profile_valid
        from scripts.run_etfiq_batch_route import registered_attempt_split, render_attempt_split

        ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
        candidate_guard, candidate_main = render_attempt_split(ledger)
        guard, main = registered_attempt_split(ledger)
        self.assertEqual(
            guard,
            candidate_guard.replace(b"PROPOSED unregistered TEST-only", b"Registered TEST-only", 1),
        )
        self.assertEqual(main, candidate_main)
        for key, expected in (
            ("BR-C-ETFIQ-ATTEMPT-GUARD-01", guard),
            ("BR-C-ETFIQ-ATTEMPT-02", main),
        ):
            row = next(item for item in ledger["migrations"] if item["id"] == key)
            self.assertTrue(runtime_profile_valid(row["contract"]))
            self.assertEqual(row["status"], "TEST_ONLY")
            self.assertEqual(row["sha256"], hashlib.sha256(expected).hexdigest())
            self.assertEqual(row["sha256"], PROFILES[row["contract"]["test_profile"]]["sha256"])
            missing = deepcopy(ledger)
            missing["migrations"] = [item for item in missing["migrations"] if item["id"] != key]
            with self.assertRaises(ValueError):
                registered_attempt_split(missing)
            drift = deepcopy(ledger)
            next(item for item in drift["migrations"] if item["id"] == key)["depends_on"] = []
            with self.assertRaises(ValueError):
                registered_attempt_split(drift)
            drift = deepcopy(ledger)
            next(item for item in drift["migrations"] if item["id"] == key)["status"] = "PROD"
            with self.assertRaises(ValueError):
                registered_attempt_split(drift)

    def test_vintage_candidate_exact_and_all_cases_required(self):
        from copy import deepcopy
        from unittest.mock import patch

        from scripts.run_etfiq_batch_route import (
            registered_vintage_candidate,
            render_vintage_candidate,
            run_vintage_candidate,
        )
        from scripts.run_etfiq_prepare_response import remap

        ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
        candidate = render_vintage_candidate(ledger)
        self.assertEqual(
            hashlib.sha256(candidate).hexdigest(),
            "e200ecb598dbf9974a99e95c6fce4b0fbd8b1713adb997d313d840d887be0499",
        )
        self.assertEqual(candidate, registered_vintage_candidate(ledger))
        for field, value in (("status", "PROD"), ("depends_on", [])):
            drift = deepcopy(ledger)
            row = next(
                item for item in drift["migrations"] if item["id"] == "BR-C-ETFIQ-PREPARE-04"
            )
            row[field] = value
            with self.assertRaises(ValueError):
                registered_vintage_candidate(drift)
        missing = deepcopy(ledger)
        missing["migrations"] = [
            row for row in missing["migrations"] if row["id"] != "BR-C-ETFIQ-PREPARE-04"
        ]
        with self.assertRaises(ValueError):
            registered_vintage_candidate(missing)
        with patch("scripts.run_etfiq_batch_route.subprocess.run") as execute:
            run_vintage_candidate(["synthetic-psql"], ledger, [])
        self.assertEqual(execute.call_count, 9)
        for call in execute.call_args_list:
            self.assertIn(remap(candidate), call.kwargs["input"])
            self.assertNotIn(b"__P02_CASE__", call.kwargs["input"])
            self.assertNotIn(b"__P02_FIXED__", call.kwargs["input"])

    def test_ambiguity_candidate_requires_exact_registration_and_cases(self):
        from copy import deepcopy
        from unittest.mock import patch

        from scripts.run_etfiq_batch_route import (
            registered_ambiguity_candidate,
            run_family_diagnostics,
        )
        from scripts.run_etfiq_prepare_response import remap

        ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
        candidate = registered_ambiguity_candidate(ledger)
        self.assertEqual(
            hashlib.sha256(candidate).hexdigest(),
            "1b4b57ec90686d56643acb808e54908fce0dab5ff9b21691d02d72388e1bf72f",
        )
        for field, value in (("status", "PROD"), ("depends_on", [])):
            drift = deepcopy(ledger)
            row = next(
                item for item in drift["migrations"] if item["id"] == "BR-C-ETFIQ-PREPARE-05"
            )
            row[field] = value
            with self.assertRaises(ValueError):
                registered_ambiguity_candidate(drift)
        with patch("scripts.run_etfiq_batch_route.subprocess.run") as execute:
            run_family_diagnostics(["synthetic-psql"], ledger, [], ambiguity=True)
        self.assertEqual(execute.call_count, 16)
        for call in execute.call_args_list:
            self.assertIn(remap(candidate), call.kwargs["input"])
            self.assertNotIn(b"__P02_CASE__", call.kwargs["input"])
        for case in (
            b"conflict_stale_first",
            b"conflict_fresh_first",
            b"repeat_stale",
            b"price_conflict",
        ):
            self.assertTrue(any(case in call.kwargs["input"] for call in execute.call_args_list))

    def test_diagnostic_candidate_exact_reversible_and_legacy_case(self):
        from copy import deepcopy
        from unittest.mock import patch

        from scripts.run_etfiq_batch_route import (
            registered_family_diagnostics,
            render_family_diagnostics,
            run_family_diagnostics,
        )
        from scripts.run_etfiq_prepare_response import remap

        ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
        candidates = render_family_diagnostics(ledger)
        self.assertEqual(len(candidates), 4)
        self.assertEqual(candidates, registered_family_diagnostics(ledger))
        for successor in (
            "BR-B-ETFIQ-05",
            "BR-B-ETFIQ-06",
            "BR-C-ETFIQ-CAPTURE-02",
            "BR-C-ETFIQ-EVENTBIND-02",
        ):
            for field, value in (("status", "PROD"), ("depends_on", [])):
                drift = deepcopy(ledger)
                row = next(item for item in drift["migrations"] if item["id"] == successor)
                row[field] = value
                with self.assertRaises(ValueError):
                    registered_family_diagnostics(drift)
            missing = deepcopy(ledger)
            missing["migrations"] = [row for row in missing["migrations"] if row["id"] != successor]
            with self.assertRaises(ValueError):
                registered_family_diagnostics(missing)
        for key in candidates:
            drift = deepcopy(ledger)
            next(row for row in drift["migrations"] if row["id"] == key)["status"] = "PROD"
            with self.assertRaises(ValueError):
                render_family_diagnostics(drift)
        with patch("scripts.run_etfiq_batch_route.subprocess.run") as execute:
            run_family_diagnostics(["synthetic-psql"], ledger, [])
        self.assertEqual(execute.call_count, 10)
        legacy = execute.call_args_list[8].kwargs["input"]
        self.assertIn(b"diagnostic_enabled boolean:=false;", legacy)
        for key, (raw, _) in candidates.items():
            if key == "BR-C-ETFIQ-CAPTURE-01":
                self.assertNotIn(remap(raw), legacy)
            else:
                self.assertIn(remap(raw), legacy)
            self.assertIn(remap(raw), execute.call_args_list[0].kwargs["input"])
