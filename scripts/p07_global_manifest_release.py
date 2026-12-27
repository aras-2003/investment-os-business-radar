"""Pin the P07 global manifest candidate; reject incomplete runtime qualification."""

import base64
import json
import re
from datetime import datetime
from typing import NamedTuple

from scripts.deploy_bls_cutover import private_api
from scripts.etfiq_recovery_rehearsal import fragment
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "P07_GLOBAL_MANIFEST"
SCOPE = "P07_GLOBAL_MANIFEST_V2"
CANDIDATE_SHA256 = "cae55062fd3a4b01b0dbf3e778ba6e52556c08c5fafbb93721284f3f2f50b152"
FILES = {
    "forward.sql",
    "inverse.sql",
    "protected-baseline.sql",
    "protected-preflight.sql",
    "protected-idle.sql",
    "protected-verify.sql",
    "qualification.json",
    "README.md",
}
REVIEWS = {"exact_source", "concurrency", "natural_runtime", "performance", "rollback", "lineage"}


class Prepared(NamedTuple):
    baseline: str
    rehearsal: str
    install: str
    readback: str


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid public commit")
    raw = read(commit, "scripts/p07_global_manifest_release.py").decode()
    if f'CANDIDATE_SHA256 = "{CANDIDATE_SHA256}"' not in raw:
        raise ValueError("P07 source identity drift")
    return CANDIDATE_SHA256


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def read_file(private, name, fetch=private_api):
    if not SHA.fullmatch(private) or name not in FILES | {"manifest.json"}:
        raise ValueError("Invalid P07 artifact")
    path = f"releases/packages/p07/global-manifest-v2/{name}"
    row = fetch(f"contents/{path}?ref={private}")
    if (
        row.get("type") != "file"
        or row.get("path") != path
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= 524288
        or not isinstance(row.get("content"), str)
        or len(row["content"]) > 1048576
    ):
        raise ValueError("Invalid P07 artifact file")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("P07 file size drift")
    return raw


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or evidence["commit"] != commit
        or candidate != CANDIDATE_SHA256
        or evidence["candidate_sha256"] != candidate
        or not SHA.fullmatch(evidence["private_commit"])
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["global_manifest_install_allowed"] is not True
        or evidence["scheduler_change_allowed"] is not False
        or evidence["source_rights_change_allowed"] is not False
        or evidence["replay_allowed"] is not False
        or evidence["delivery_full_override_allowed"] is not False
    ):
        raise ValueError("P07 release identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    reviews = evidence["reviews"]
    if (
        stamp.tzinfo is None
        or not 0 <= (now - stamp).total_seconds() <= 86400
        or not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(v, str) and v.strip() for v in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Missing or stale P07 review")


def validate_qualification(raw):
    proof = json.loads(raw)
    tests = proof["tests"]
    baseline = proof["baseline"]
    concurrency = proof["concurrency"]
    if (
        proof["package"] != SCOPE
        or proof["status"] != "TEST_GLOBAL_RUNTIME_PASS_PROTECTED_CD_PENDING"
        or baseline["actual_prod_predecessor_count"] != 17
        or baseline["actual_prod_baseline_match"] is not True
        or baseline["preexisting_evidence_tables"] != 0
        or tests["literal_forward_inverse_17"] is not True
        or tests["table_protection_6"] is not True
        or tests["rollback_clean"] is not True
        or tests["provider_requests"] != 0
        or tests["prod_mutations"] != 0
        or tests["parallel_sessions_verified"] is not True
        or tests["natural_runtime_verified"] is not True
        or tests["production_size_performance_verified"] is not True
        or tests["full_due_manifest_verified"] is not False
        or concurrency["scope"] != "EXACT_IDLE_GUARD_REAL_OVERLAP"
        or concurrency["holder_pid"] == concurrency["contender_pid"]
        or concurrency["other_holder_count"] != 1
        or concurrency["contender_acquired"] is not False
        or concurrency["guard_rejection"] != "P07_MANIFEST_AFFECTED_BUSY"
        or concurrency["post_release_guard"] != "IDLE_AFTER_RELEASE_PASS"
        or concurrency["cleanup"]["admission_locks"] != 0
    ):
        raise ValueError("P07 global manifest runtime qualification incomplete")


def prepare(private, read=read_file):
    raw = read(private, "manifest.json")
    if digest(raw) != CANDIDATE_SHA256:
        raise ValueError("P07 manifest drift")
    manifest = json.loads(raw)
    if (
        set(manifest) != {"schema_version", "package", "scope", "status", "files"}
        or type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
        or manifest["package"] != PACKAGE
        or manifest["scope"] != SCOPE
        or manifest["status"] != "CANDIDATE_NOT_AUTHORIZED"
        or not isinstance(manifest["files"], dict)
        or set(manifest["files"]) != FILES
    ):
        raise ValueError("P07 manifest contract")
    files = {name: read(private, name) for name in FILES}
    if any(digest(raw) != manifest["files"][name] for name, raw in files.items()):
        raise ValueError("P07 artifact drift")
    validate_qualification(files["qualification.json"])
    forward, inverse, preflight, idle, baseline, verify_sql = (
        fragment(files[name])
        for name in (
            "forward.sql",
            "inverse.sql",
            "protected-preflight.sql",
            "protected-idle.sql",
            "protected-baseline.sql",
            "protected-verify.sql",
        )
    )
    # Acquire affected route locks before checking the exact baseline.
    start = ("BEGIN;", idle, preflight, forward, verify_sql)
    return Prepared(
        baseline="\n".join(("BEGIN READ ONLY;", preflight, "ROLLBACK;\n")),
        rehearsal="\n".join((*start, inverse, baseline, "ROLLBACK;\n")),
        install="\n".join((*start, "COMMIT;\n")),
        readback="\n".join(("BEGIN READ ONLY;", verify_sql, "ROLLBACK;\n")),
    )
