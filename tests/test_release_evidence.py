import copy
import io
import json
import unittest
import zipfile

from scripts.release_evidence import (
    JOBS,
    LEDGER,
    digest,
    make_bundle,
    validate_archive,
    validate_run,
)
from scripts.write_ci_summary import GATES, evidence

COMMIT = "a" * 40
REPO = "example/example"
RUN = "123"
PATH = "business-radar/bronze/example/v1.sql"
SQL = b"SELECT 1;\n"


def source(commit, path):
    if commit != COMMIT:
        raise ValueError("Wrong commit")
    if path == PATH:
        return SQL
    if path == LEDGER:
        return json.dumps(
            {
                "scope": "PUBLIC_TEST_REHEARSAL_ONLY",
                "migrations": [{"path": PATH, "status": "TEST_ONLY", "sha256": digest(SQL)}],
            }
        ).encode()
    raise ValueError("Unexpected file")


def archive_bytes(report, bundle):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("quality-report.md", "Synthetic")
        archive.writestr("quality-report.json", json.dumps(report))
        archive.writestr("test-candidate.zip", bundle)
    return buffer.getvalue()


class ReleaseEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.bundle = make_bundle(COMMIT, source)
        env = {key: "success" for key, _, _ in GATES}
        env.update(
            CANDIDATE_SHA=COMMIT,
            GITHUB_SHA=COMMIT,
            GITHUB_RUN_ID=RUN,
            GITHUB_RUN_ATTEMPT="1",
            GITHUB_EVENT_NAME="push",
        )
        self.report = evidence(env, COMMIT)
        self.report["test_bundle_sha256"] = digest(self.bundle)
        self.raw = archive_bytes(self.report, self.bundle)
        self.run = {
            "id": 123,
            "head_sha": COMMIT,
            "head_branch": "main",
            "event": "push",
            "status": "completed",
            "conclusion": "success",
            "path": ".github/workflows/architecture-ci.yml",
            "repository": {"full_name": REPO},
            "head_repository": {"full_name": REPO},
            "run_attempt": 1,
        }
        self.jobs = {
            "total_count": len(JOBS),
            "jobs": [
                {
                    "name": name,
                    "status": "completed",
                    "conclusion": "success",
                    "head_sha": COMMIT,
                    "run_id": 123,
                    "run_attempt": 1,
                }
                for name in JOBS
            ],
        }
        self.artifact = {
            "id": 1,
            "name": "quality-evidence-123-1",
            "expired": False,
            "digest": "sha256:" + digest(self.raw),
            "size_in_bytes": len(self.raw),
            "workflow_run": {"id": 123, "head_sha": COMMIT},
        }
        self.artifacts = {"total_count": 1, "artifacts": [self.artifact]}

    def check_run(self):
        return validate_run(self.run, self.jobs, self.artifacts, REPO, COMMIT, RUN)

    def test_exact_main_evidence(self):
        artifact = self.check_run()
        self.assertEqual(
            validate_archive(self.raw, artifact, COMMIT, RUN, 1, self.bundle),
            digest(self.bundle),
        )

    def test_deterministic_bundle(self):
        self.assertEqual(self.bundle, make_bundle(COMMIT, source))

    def test_control_plane_test_bundle_scope(self):
        path = "business-radar/control-plane/orchestration/plan.sql"
        contract = {
            "id": "C.SHARED.PLAN.001",
            "source": path,
            "layer": "control-plane",
            "test_profile": "pure_plpgsql_v1",
            "type": "PLAN",
            "class": "atomic",
            "status": "PILOT_NOT_CONNECTED",
            "side_effects": [],
            "depends_on": [],
        }
        entry = {
            "path": path,
            "status": "TEST_ONLY",
            "sha256": digest(SQL),
            "process_id": contract["id"],
            "contract": contract,
        }

        def read_file(commit, name):
            if name == LEDGER:
                return json.dumps(
                    {"scope": "PUBLIC_TEST_REHEARSAL_ONLY", "migrations": [entry]}
                ).encode()
            if name == entry["path"]:
                return SQL
            raise ValueError("Unexpected path")

        with zipfile.ZipFile(io.BytesIO(make_bundle(COMMIT, read_file))) as archive:
            self.assertEqual(archive.read(path), SQL)
        for key, invalid in (
            ("test_profile", "unqualified"),
            ("type", "DISPATCH"),
            ("side_effects", ["network"]),
            ("layer", "gold"),
            ("source", "business-radar/control-plane/other.sql"),
        ):
            old = contract[key]
            contract[key] = invalid
            with self.subTest(key=key), self.assertRaises(ValueError):
                make_bundle(COMMIT, read_file)
            contract[key] = old
        entry["status"] = "PROD"
        with self.assertRaises(ValueError):
            make_bundle(COMMIT, read_file)

    def test_control_execution_schema_bundle(self):
        from scripts.check_bronze_schema import CONTROL_IDENTITY, CONTROL_PROFILE
        from scripts.release_evidence import valid_bundle_scope

        path = "business-radar/control-plane/audit/execution_schema_v1.sql"
        contract = {
            "id": "C.SHARED.EXECUTION.001",
            "source": path,
            "layer": "control-plane",
            "class": "atomic",
            "type": "SCHEMA",
            "implementation": CONTROL_IDENTITY,
            "test_profile": CONTROL_PROFILE,
            "status": "PILOT_NOT_CONNECTED",
            "depends_on": [],
            "side_effects": ["create_execution_table"],
            "resource_budget": {
                "max_formatted_loc": 100,
                "relation_reads": 0,
                "writes": 0,
                "network_calls": 0,
            },
        }
        entry = {"path": path, "process_id": contract["id"], "contract": contract}
        self.assertTrue(valid_bundle_scope(entry))
        contract["side_effects"].append("grant_access")
        self.assertFalse(valid_bundle_scope(entry))

    def test_control_pair_schema_bundle(self):
        from scripts.check_bronze_schema import CONTROL_IDENTITY, CONTROL_PAIR_PROFILE
        from scripts.release_evidence import valid_bundle_scope

        path = "business-radar/control-plane/audit/execution_schema_v2.sql"
        contract = {
            "id": "C.SHARED.EXECUTION.001",
            "source": path,
            "layer": "control-plane",
            "class": "atomic",
            "type": "SCHEMA",
            "implementation": CONTROL_IDENTITY,
            "test_profile": CONTROL_PAIR_PROFILE,
            "status": "PILOT_NOT_CONNECTED",
            "depends_on": [],
            "side_effects": ["extend_execution_scope"],
            "resource_budget": {
                "max_formatted_loc": 100,
                "relation_reads": 0,
                "writes": 0,
                "network_calls": 0,
            },
        }
        entry = {"path": path, "process_id": contract["id"], "contract": contract}
        self.assertTrue(valid_bundle_scope(entry))
        contract["side_effects"].append("grant_access")
        self.assertFalse(valid_bundle_scope(entry))
        contract["side_effects"] = ["extend_execution_scope"]
        contract["test_profile"] = "unqualified"
        self.assertFalse(valid_bundle_scope(entry))

    def test_control_single_schema_bundle(self):
        from scripts.check_bronze_schema import CONTROL_IDENTITY, CONTROL_SINGLE_PROFILE
        from scripts.release_evidence import valid_bundle_scope

        path = "business-radar/control-plane/audit/execution_schema_v3.sql"
        contract = {
            "id": "C.SHARED.EXECUTION.001",
            "source": path,
            "layer": "control-plane",
            "class": "atomic",
            "type": "SCHEMA",
            "implementation": CONTROL_IDENTITY,
            "test_profile": CONTROL_SINGLE_PROFILE,
            "status": "PILOT_NOT_CONNECTED",
            "depends_on": [],
            "side_effects": ["extend_execution_scope"],
            "resource_budget": {
                "max_formatted_loc": 100,
                "relation_reads": 0,
                "writes": 0,
                "network_calls": 0,
            },
        }
        entry = {"path": path, "process_id": contract["id"], "contract": contract}
        self.assertTrue(valid_bundle_scope(entry))
        contract["side_effects"].append("grant_access")
        self.assertFalse(valid_bundle_scope(entry))
        contract["side_effects"] = ["extend_execution_scope"]
        contract["test_profile"] = "unqualified"
        self.assertFalse(valid_bundle_scope(entry))

    def test_shared_retrieval_schema_bundle(self):
        from scripts.check_bronze_schema import (
            EXPECTED_RETRIEVAL_EVENT,
            RETRIEVAL_EVENT_IDENTITY,
            RETRIEVAL_EVENT_PROFILE,
        )

        path = "business-radar/control-plane/audit/retrieval_event_schema_v1.sql"
        sql = EXPECTED_RETRIEVAL_EVENT.encode()
        contract = {
            "id": "C.SHARED.RETRIEVAL.001",
            "source": path,
            "layer": "control-plane",
            "class": "atomic",
            "type": "SCHEMA",
            "implementation": RETRIEVAL_EVENT_IDENTITY,
            "test_profile": RETRIEVAL_EVENT_PROFILE,
            "status": "PILOT_NOT_CONNECTED",
            "depends_on": ["B.SHARED.CAPTURE.001", "C.SHARED.EXECUTION.001"],
            "side_effects": ["create_retrieval_event_table"],
            "resource_budget": {
                "max_formatted_loc": 100,
                "relation_reads": 0,
                "writes": 0,
                "network_calls": 0,
            },
        }
        entry = {
            "path": path,
            "process_id": contract["id"],
            "contract": contract,
            "status": "TEST_ONLY",
            "sha256": digest(sql),
        }

        def read_file(commit, name):
            if name == LEDGER:
                return json.dumps(
                    {"scope": "PUBLIC_TEST_REHEARSAL_ONLY", "migrations": [entry]}
                ).encode()
            if name == path:
                return sql
            raise ValueError("Unexpected path")

        with zipfile.ZipFile(io.BytesIO(make_bundle(COMMIT, read_file))) as archive:
            self.assertEqual(archive.read(path), sql)
        for key, invalid in (
            ("test_profile", "unqualified"),
            ("implementation", "public.other_table"),
            ("status", "ACTIVE"),
            ("side_effects", ["grant_access"]),
            ("depends_on", []),
            ("id", "C.SHARED.OTHER.001"),
            ("source", "business-radar/control-plane/audit/other.sql"),
        ):
            old = contract[key]
            contract[key] = invalid
            with self.subTest(key=key), self.assertRaises(ValueError):
                make_bundle(COMMIT, read_file)
            contract[key] = old
        entry["path"] = "business-radar/control-plane/audit/other.sql"
        contract["source"] = entry["path"]
        with self.assertRaises(ValueError):
            make_bundle(COMMIT, read_file)
        entry["path"] = path
        contract["source"] = path
        entry["status"] = "PROD"
        with self.assertRaises(ValueError):
            make_bundle(COMMIT, read_file)
        entry["status"] = "TEST_ONLY"
        entry["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            make_bundle(COMMIT, read_file)

    def test_modified_migration_bytes(self):
        with self.assertRaises(ValueError):
            make_bundle(
                COMMIT, lambda commit, path: b"changed" if path == PATH else source(commit, path)
            )

    def test_wrong_run_event_branch_sha_or_repo(self):
        for field, value in (
            ("event", "pull_request"),
            ("head_branch", "feature"),
            ("head_sha", "b" * 40),
            ("path", ".github/workflows/other.yml"),
            ("head_repository", {"full_name": "other/repo"}),
        ):
            original = self.run[field]
            with self.subTest(field=field):
                self.run[field] = value
                with self.assertRaises(ValueError):
                    self.check_run()
                self.run[field] = original

    def test_missing_failed_or_stale_job(self):
        original = copy.deepcopy(self.jobs)
        for field, value in (("conclusion", "failure"), ("run_attempt", 2)):
            self.jobs["jobs"][0][field] = value
            with self.assertRaises(ValueError):
                self.check_run()
            self.jobs = copy.deepcopy(original)
        self.jobs["jobs"].pop()
        with self.assertRaises(ValueError):
            self.check_run()

    def test_expired_or_missing_artifact(self):
        self.artifact["expired"] = True
        with self.assertRaises(ValueError):
            self.check_run()
        self.artifacts["artifacts"] = []
        with self.assertRaises(ValueError):
            self.check_run()

    def test_download_tampering(self):
        with self.assertRaises(ValueError):
            validate_archive(self.raw + b"bad", self.artifact, COMMIT, RUN, 1, self.bundle)

    def test_false_pass_report_rejected(self):
        self.report["prerequisite_jobs"]["SQL"] = "failure"
        raw = archive_bytes(self.report, self.bundle)
        self.artifact["digest"] = "sha256:" + digest(raw)
        with self.assertRaises(ValueError):
            validate_archive(raw, self.artifact, COMMIT, RUN, 1, self.bundle)

    def test_bundle_replacement_even_with_updated_digests(self):
        changed = b"replacement"
        self.report["test_bundle_sha256"] = digest(changed)
        raw = archive_bytes(self.report, changed)
        self.artifact["digest"] = "sha256:" + digest(raw)
        with self.assertRaises(ValueError):
            validate_archive(raw, self.artifact, COMMIT, RUN, 1, self.bundle)

    def test_pr_evidence_cannot_be_promoted(self):
        self.report["event"] = "pull_request"
        raw = archive_bytes(self.report, self.bundle)
        self.artifact["digest"] = "sha256:" + digest(raw)
        with self.assertRaises(ValueError):
            validate_archive(raw, self.artifact, COMMIT, RUN, 1, self.bundle)
