"""Pin the private P07 archive isolation package, preserving protected CD."""

import base64
import json
import re
from datetime import datetime
from typing import NamedTuple

from scripts.deploy_bls_cutover import private_api
from scripts.etfiq_recovery_rehearsal import fragment
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "P07_ARCHIVE_FAULT_ISOLATION"
SCOPE = "P07_ARCHIVE_FAULT_ISOLATION_V1"
CANDIDATE_SHA256 = "c7c09e078e0631017890ee675079188235c991d36499768d15e959b40fcc21c0"
FILES = {
    "forward.sql",
    "inverse.sql",
    "protected-baseline.sql",
    "protected-idle.sql",
    "protected-shared.sql",
    "protected-verify.sql",
    "qualification.json",
    "README.md",
}
REVIEWS = {"exact_source", "receipt_binding", "fault_isolation", "rollback"}


class Prepared(NamedTuple):
    baseline: str
    rehearsal: str
    install: str
    readback: str


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid public commit")
    raw = read(commit, "scripts/p07_archive_fault_isolation_release.py").decode()
    if f'CANDIDATE_SHA256 = "{CANDIDATE_SHA256}"' not in raw:
        raise ValueError("P07 source identity drift")
    return CANDIDATE_SHA256


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def read_file(private, name, fetch=private_api):
    if not SHA.fullmatch(private) or name not in FILES | {"manifest.json"}:
        raise ValueError("Invalid P07 artifact")
    path = f"releases/packages/p07/archive-fault-isolation-v1/{name}"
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
        or evidence["source_finalization_install_allowed"] is not True
        or evidence["scheduler_change_allowed"] is not False
        or evidence["source_rights_change_allowed"] is not False
        or evidence["replay_allowed"] is not False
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
    if (
        proof["package"] != SCOPE
        or proof["status"] != "TEST_ACTUAL_NAME_DDL_AND_COMPONENTS_QUALIFIED_PROTECTED_CD_PENDING"
        or proof["prod_write_count"] != 0
        or tests["source_finalizer"] != 4
        or tests["identical_repeat"] != 4
        or tests["bound_failure_attempts"] != 3
        or tests["injected_failure_paths"] != 8
        or tests["attempt_caps"] != 2
        or tests["actual_name_forward_inverse"] != 5
        or tests["definition_compile"] != 5
        or tests["gold_archive_created"] != 0
        or tests["inverse_after_settlement_rejected"] is not True
        or tests["rollback_cleanup"]
        != {"occurrences": 0, "receipts": 0, "mock_http": 0, "attempts": 0, "active_cron": 0}
    ):
        raise ValueError("P07 incomplete TEST qualification")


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
    # The immutable manifest binds hosted TEST evidence; no vendor payload is in Git.
    forward, inverse, shared, idle, baseline, verify_sql = (
        fragment(files[name])
        for name in (
            "forward.sql",
            "inverse.sql",
            "protected-shared.sql",
            "protected-idle.sql",
            "protected-baseline.sql",
            "protected-verify.sql",
        )
    )
    start = ("BEGIN;", shared, idle, baseline, forward, verify_sql, shared)
    return Prepared(
        baseline="\n".join(("BEGIN READ ONLY;", shared, baseline, "ROLLBACK;\n")),
        rehearsal="\n".join((*start, inverse, baseline, shared, "ROLLBACK;\n")),
        install="\n".join((*start, "COMMIT;\n")),
        readback="\n".join(("BEGIN READ ONLY;", shared, verify_sql, "ROLLBACK;\n")),
    )
