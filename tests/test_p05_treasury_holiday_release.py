import copy
import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from scripts import p05_treasury_holiday_release as release
from scripts.candidate_private_preflight import check_origin
from scripts.deploy_bls_cutover import PUBLIC
from scripts.release_packages import require_package


class TreasuryHolidayReleaseTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.evidence = {
            "scope": release.SCOPE,
            "commit": "a" * 40,
            "candidate_sha256": release.CANDIDATE_SHA256,
            "private_commit": "b" * 40,
            "project_ref": "x" * 20,
            "treasury_holiday_parser_allowed": True,
            "schedule_change_allowed": False,
            "permission_change_allowed": False,
            "source_rights_change_allowed": False,
            "sec_activation_allowed": False,
            "replay_allowed": False,
            "gold_change_allowed": False,
            "provider_limit_change_allowed": False,
            "reviewed_at": self.now.isoformat(),
            "rulesets": {},
            "reviews": {key: "qualified" for key in release.REVIEWS},
        }
        self.proof = {
            "package": release.PACKAGE,
            "status": "CATALOG_REHEARSED_CANDIDATE",
            "production_read_only_baseline": "PASS",
            "prod_existing_rows_checked": 67,
            "prod_existing_rows_rejected": 0,
            "test": {
                "component_checks_passed": 44,
                "component_checks_total": 44,
                "bound_checks_passed": 6,
                "bound_checks_total": 6,
                "populated_test_rows": 28,
                "literal_original_inverse": "PASS",
                "formatted_forward": "PASS",
                "formatted_inverse": "PASS",
                "exact_predecessor": "PASS",
                "exact_successor": "PASS",
                "locks": "PASS",
                "outer_rollback": "PASS",
                "postcheck": "PASS",
                "acl_preserved": True,
                "environment_guard": "TEST_ADAPTED_TEMP",
                "active_crons": 0,
                "pending": 0,
                "http_pending": 0,
                "provider_requests": 0,
                "production_mutations": 0,
                "max_source_line": 116,
            },
        }

    def validate(self, evidence):
        release.validate_evidence(evidence, "a" * 40, release.CANDIDATE_SHA256, self.now)

    def test_exact_authorization_and_scope(self):
        self.validate(self.evidence)
        for key in (
            "treasury_holiday_parser_allowed",
            "schedule_change_allowed",
            "permission_change_allowed",
            "source_rights_change_allowed",
            "sec_activation_allowed",
            "replay_allowed",
            "gold_change_allowed",
            "provider_limit_change_allowed",
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.validate(dict(self.evidence, **{key: not self.evidence[key]}))
        for key, value in (
            ("commit", "c" * 40),
            ("scope", "OTHER"),
            ("candidate_sha256", "0" * 64),
            ("reviewed_at", (self.now - timedelta(days=2)).isoformat()),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.validate(dict(self.evidence, **{key: value}))

    def test_literal_and_mock_qualification_required(self):
        release.validate_qualification(json.dumps(self.proof))
        for key, value in (
            ("formatted_inverse", "FAIL"),
            ("bound_checks_passed", 5),
            ("environment_guard", "UNKNOWN"),
            ("max_source_line", 121),
            ("component_checks_passed", 43),
            ("acl_preserved", False),
            ("provider_requests", 1),
            ("production_mutations", 1),
            ("pending", 1),
        ):
            proof = copy.deepcopy(self.proof)
            proof["test"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                release.validate_qualification(json.dumps(proof))

    def test_frozen_artifacts_and_transaction_boundaries(self):
        files = {
            "forward.sql": b"SELECT 'baseline';\n-- BEGIN MUTATION\nSELECT 'successor';",
            "rollback.sql": b"SELECT 'inverse';",
            "verification.sql": b"SELECT 'readback';",
            "test-evidence.json": json.dumps(self.proof).encode(),
        }
        manifest = {
            "schema_version": 1,
            "package": release.PACKAGE,
            "scope": "CATALOG_REHEARSED_CANDIDATE",
            "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()},
        }
        files["manifest.json"] = json.dumps(manifest).encode()
        digest = hashlib.sha256(files["manifest.json"]).hexdigest()
        with patch.object(release, "CANDIDATE_SHA256", digest):
            prepared = release.prepare("b" * 40, lambda *_args: files[_args[-1]])
            self.assertEqual(prepared.baseline, "BEGIN READ ONLY;\nSELECT 'baseline';\nROLLBACK;\n")
            self.assertIn("SELECT 'successor';", prepared.rehearsal)
            self.assertIn("SELECT 'inverse';", prepared.rehearsal)
            self.assertTrue(prepared.rehearsal.endswith("ROLLBACK;\n"))
            self.assertNotIn("inverse", prepared.install)
            self.assertTrue(prepared.install.endswith("COMMIT;\n"))
            self.assertIn("BEGIN READ ONLY;", prepared.readback)
            files["forward.sql"] += b"SELECT 'drift';"
            with self.assertRaises(ValueError):
                release.prepare("b" * 40, lambda *_args: files[_args[-1]])

    def test_missing_or_duplicate_boundary_rejected(self):
        for sql in ("SELECT 1;", "SELECT 1;\n-- BEGIN MUTATION\n-- BEGIN MUTATION"):
            with self.assertRaises(ValueError):
                release.read_only_baseline(sql)

    def test_no_candidate_preflight_or_other_package(self):
        self.assertEqual(require_package(release.PACKAGE), release.PACKAGE)
        with self.assertRaises(ValueError):
            check_origin(
                {
                    "GITHUB_SHA": "a" * 40,
                    "BR_RELEASE_PACKAGE": release.PACKAGE,
                    "GITHUB_REPOSITORY": PUBLIC,
                    "GITHUB_REF": "refs/heads/main",
                    "GITHUB_EVENT_NAME": "workflow_dispatch",
                    "GITHUB_ACTOR": PUBLIC.split("/")[0],
                    "GITHUB_RUN_ATTEMPT": "1",
                    "BR_RELEASE_MODE": "preflight",
                }
            )


if __name__ == "__main__":
    unittest.main()
