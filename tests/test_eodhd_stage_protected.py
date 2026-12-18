"""Private qualification, protected preflight identity and schema-only admission."""

import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from scripts import eodhd_stage_identity as ident
from scripts.check_package_cd_protection import check_approval
from scripts.deploy_eodhd_stage import REVIEWS, SCOPE, validate_evidence
from scripts.eodhd_stage_private import FILES, build_inputs
from scripts.eodhd_stage_release import digest
from scripts.release_packages import execute_package, verify_artifact
from scripts.resolve_package_release import resolve
from tests.test_eodhd_stage_target import BASELINE, COMMIT, PRIOR, pins

PRIVATE = "b" * 40
CANDIDATE = "c" * 64
REPO = "owner/repo"


class P01ProtectedTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 18, tzinfo=timezone.utc)
        self.evidence = {
            "scope": SCOPE,
            "commit": COMMIT,
            "private_commit": PRIVATE,
            "candidate_sha256": CANDIDATE,
            "preflight_run_id": "1",
            "qualification_sha256": "d" * 64,
            "project_ref": "x" * 20,
            "activation_allowed": False,
            "transport_hold": True,
            "stage_scope": "SCHEMA_ONLY",
            "reviewed_at": self.now.isoformat(),
            "reviews": dict.fromkeys(REVIEWS, "synthetic"),
            "rulesets": {},
        }

    def test_exact_owner_review(self):
        validate_evidence(self.evidence, COMMIT, PRIVATE, CANDIDATE, "1", self.now)
        for changes in (
            {"activation_allowed": True},
            {"transport_hold": False},
            {"private_commit": COMMIT},
            {"preflight_run_id": "2"},
            {"reviewed_at": "2026-12-01T00:00:00+00:00"},
            {"reviews": {}},
        ):
            with self.assertRaises(ValueError):
                validate_evidence(
                    self.evidence | changes, COMMIT, PRIVATE, CANDIDATE, "1", self.now
                )
        review = {
            "state": "approved",
            "user": {"login": "owner"},
            "environments": [{"name": "production"}],
        }
        check_approval([review], "owner", COMMIT, CANDIDATE, "EODHD_STAGE", PRIVATE, bound_run=True)
        with self.assertRaises(ValueError):
            check_approval([review], "owner", COMMIT, CANDIDATE, "EODHD_STAGE", "", bound_run=True)

    def test_exact_dispatch(self):
        with patch("scripts.release_evidence.verify_main") as v:
            self.assertIsNone(verify_artifact("EODHD_STAGE", REPO, COMMIT, "1"))
            v.assert_called_once_with(REPO, COMMIT, "1")
        with patch("scripts.deploy_eodhd_stage.main", return_value=0) as d:
            self.assertEqual(execute_package("EODHD_STAGE"), 0)
            d.assert_called_once_with()
        with (
            patch("scripts.resolve_package_release.resolve_ci_run", return_value="1"),
            patch(
                "scripts.eodhd_stage_identity.resolve_preflight",
                return_value=(PRIVATE, CANDIDATE, "2"),
            ),
        ):
            self.assertEqual(resolve(REPO, COMMIT, "EODHD_STAGE"), ("1", PRIVATE, CANDIDATE, "2"))

    def test_protection_denial_before_private_or_db_access(self):
        from scripts.deploy_bls_cutover import PUBLIC
        from scripts.deploy_eodhd_stage import main

        envelope = json.dumps(
            {"schema_version": 1, "package": "EODHD_STAGE", "evidence": self.evidence}
        )
        env = {
            "BR_RELEASE_PACKAGE": "EODHD_STAGE",
            "GITHUB_REPOSITORY": PUBLIC,
            "GITHUB_SHA": COMMIT,
            "PRIVATE_SHA": PRIVATE,
            "CANDIDATE_SHA256": CANDIDATE,
            "BLS_PREFLIGHT_RUN_ID": "1",
            "BR_RELEASE_EVIDENCE": envelope,
        }
        with (
            patch.dict("os.environ", env, clear=True),
            patch("scripts.deploy_eodhd_stage.protection_main", return_value=1),
            patch("scripts.deploy_eodhd_stage.load_plan") as load,
            patch("scripts.deploy_eodhd_stage.psql") as db,
        ):
            self.assertEqual(main(), 1)
            load.assert_not_called()
            db.assert_not_called()

    def test_preflight_metadata_and_jobs(self):
        prefix = "2026-12-18T12:00:00.001Z "
        log = (
            "\n".join(
                prefix + s
                for s in (
                    f"PASS: {ident.MARKER}",
                    f"Public main: {COMMIT}",
                    f"Private main: {PRIVATE}",
                    f"Candidate input SHA256: {CANDIDATE}",
                )
            )
        ).encode()
        run = {
            "id": 2,
            "head_sha": COMMIT,
            "head_branch": "main",
            "event": "workflow_dispatch",
            "path": ident.WORKFLOW,
            "display_title": "EODHD_STAGE preflight",
            "repository": {"full_name": REPO},
            "head_repository": {"full_name": REPO},
            "actor": {"login": "owner"},
            "run_attempt": 1,
            "status": "completed",
            "conclusion": "success",
        }
        jobs = {
            "total_count": len(ident.JOBS),
            "jobs": [
                {
                    "id": i + 1,
                    "name": name,
                    "head_sha": COMMIT,
                    "run_id": 2,
                    "run_attempt": 1,
                    "status": "completed",
                    "conclusion": result,
                }
                for i, (name, result) in enumerate(ident.JOBS.items())
            ],
        }

        def fetch(_repo, path):
            if path == "actions/runs/2":
                return json.dumps(run)
            if path.endswith("jobs?per_page=100"):
                return json.dumps(jobs)
            return log

        self.assertEqual(ident.verify_preflight(REPO, COMMIT, "2", fetch), (PRIVATE, CANDIDATE))
        self.assertFalse(
            ident.valid_run(dict(run, display_title="EODHD_STAGE deploy"), REPO, COMMIT)
        )
        with self.assertRaises(ValueError):
            ident.parse_identity(log.replace(ident.MARKER.encode(), b"old candidate"), COMMIT)
        jobs["jobs"][0]["conclusion"] = "failure"
        with self.assertRaises(ValueError):
            ident.verify_preflight(REPO, COMMIT, "2", fetch)


class QualificationTests(unittest.TestCase):
    def files(self):
        evidence = {
            "schema_version": 1,
            "package": "EODHD_STAGE",
            "status": "TARGET_SCOPE_QUALIFIED_NOT_DEPLOYABLE",
            "public_main": COMMIT,
            "main_ci": {"success": True, "checks": 8},
            "target_scope": {
                "sha256": BASELINE,
                "marker": "P01_EXACT_TARGET_SCOPE_TEMP_ROUNDTRIP_PASS",
                "temp_removed": True,
                "eodhd_denied_before_and_after": True,
                "sec_row_and_hash_preserved": True,
                "restored_original_hash": True,
                "eodhd_allowed": 8,
                "invalid_denied": 11,
            },
            "target_catalog": {
                "production": {
                    "stage_functions_present": 0,
                    "stage_result_present": False,
                    "stage_trigger_present": False,
                    "scheduler_fingerprint": "e" * 64,
                },
                "production_components": pins(),
            },
            "writes": {"production": 0, "provider_calls": 0, "scheduler_changes": 0},
            "limitations": ["synthetic"],
        }
        files = dict.fromkeys(FILES, b"synthetic")
        files["evidence.json"] = json.dumps(evidence).encode()
        files["target-scope-rehearsal.sql"] = f"$p01_prior${PRIOR}$p01_prior$".encode()
        files["manifest.json"] = json.dumps(
            {
                "schema_version": 1,
                "package": "EODHD_STAGE",
                "scope": "TARGET_SCOPE_QUALIFICATION_ONLY",
                "files": {k: digest(v) for k, v in files.items()},
            }
        ).encode()
        return files

    def test_rebuild_private_inputs_and_reject_tampering(self):
        files = self.files()
        raw = build_inputs(COMMIT, files)
        self.assertEqual(raw, build_inputs(COMMIT, files))
        self.assertEqual(json.loads(raw)["prior_scope"], PRIOR)
        self.assertNotEqual(raw, build_inputs(PRIVATE, files))
        files["evidence.json"] += b" "
        with self.assertRaises(ValueError):
            build_inputs(COMMIT, files)
