"""Exact protected ETFIQ recovery rehearsal. No production installation path."""

import base64
import json
import math
import re
from datetime import datetime
from typing import NamedTuple

from scripts.deploy_bls_cutover import private_api
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "ETFIQ_RECOVERY_REHEARSAL"
SCOPE = "ETFIQ_RECOVERY_ROLLBACK_ONLY_REHEARSAL_V1"
CANDIDATE_SHA256 = "91f75bc43a8a466b69aa59f07ff52e0148f84747702174eefe30decc00a257b9"
FILES = (
    "forward.sql",
    "rollback.sql",
    "verification.sql",
    "protected-shared-precondition.sql",
    "protected-shared-postcondition.sql",
    "protected-real-job-rehearsal-guard.sql",
    "protected-real-job-rehearsal.sql",
    "protected-real-job-rollback-readback.sql",
    "test-evidence.json",
)
MAX_BYTES = 512 * 1024
REVIEWS = {"exact_source", "hosted_test", "shared_guard", "rollback_only"}
TRANSACTION_LINE = re.compile(
    r"(?im)^\s*(?:BEGIN|START TRANSACTION|COMMIT|ROLLBACK|ABORT|END TRANSACTION)\s*;"
)
PSQL_LINE = re.compile(r"(?m)^\s*\\")


class Prepared(NamedTuple):
    inverse: str
    real_job: str
    readback: str


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid public commit")
    raw = read(commit, "scripts/etfiq_recovery_rehearsal.py").decode()
    if f'CANDIDATE_SHA256 = "{CANDIDATE_SHA256}"' not in raw:
        raise ValueError("Recovery rehearsal source pin drift")
    return CANDIDATE_SHA256


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def read_file(private, name, fetch=private_api):
    if not SHA.fullmatch(private) or name not in (*FILES, "manifest.json"):
        raise ValueError("Invalid rehearsal artifact identity")
    path = f"releases/packages/etfiq-recovery/rehearsal-v2/{name}"
    row = fetch(f"contents/{path}?ref={private}")
    if (
        row.get("type") != "file"
        or row.get("path") != path
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= MAX_BYTES
        or not isinstance(row.get("content"), str)
        or len(row["content"]) > 2 * MAX_BYTES
    ):
        raise ValueError("Invalid rehearsal file")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("Rehearsal artifact size mismatch")
    return raw


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or evidence["commit"] != commit
        or candidate != CANDIDATE_SHA256
        or evidence["candidate_sha256"] != candidate
        or not SHA.fullmatch(evidence["private_commit"])
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["rehearsal_only"] is not True
        or evidence["installation_allowed"] is not False
    ):
        raise ValueError("Rehearsal release identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    reviews = evidence["reviews"]
    if (
        stamp.tzinfo is None
        or not 0 <= (now - stamp).total_seconds() <= 86400
        or not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Rehearsal review missing or stale")


def fragment(raw):
    sql = raw.decode("utf-8").strip()
    if not sql or TRANSACTION_LINE.search(sql) or PSQL_LINE.search(sql):
        raise ValueError("Unexpected transaction or psql command in fragment")
    return sql


def transaction_body(raw):
    sql = raw.decode("utf-8").strip()
    if not sql.startswith("BEGIN;\n") or not sql.endswith("\nCOMMIT;"):
        raise ValueError("Unexpected rehearsal outer transaction")
    return fragment(sql[len("BEGIN;\n") : -len("\nCOMMIT;")].encode())


def validate_test_evidence(raw):
    evidence = json.loads(raw)
    gates = evidence["gates"]
    if (
        evidence["scope"] != SCOPE
        or gates
        != {
            "regression": "PASS",
            "same_candidate_concurrency": "PASS",
            "forward_inverse": "PASS",
            "synthetic_full_job": "PASS",
            "read_only_real_inputs": "PASS",
            "production_rehearsal": "REQUIRED_IN_PROTECTED_RUN",
            "production_install": "NOT_AUTHORIZED",
            "source_profile": "OPEN_FOR_INSTALL",
        }
        or evidence["synthetic_full_job"]["result"] != "PASS_FULL_LEGACY_PRICE_JOB_SYNTHETIC_INPUTS"
        or evidence["read_only_preconditions"]["result"]
        != "PASS_READ_ONLY_REAL_REHEARSAL_PRECONDITIONS"
        or evidence["cleanup"]["attempts"] != 0
        or evidence["cleanup"]["archives"] != 0
        or evidence["cleanup"]["http_pending"] != 0
        or not 0 < evidence["specialized_source"]["canonical_helper_loc"] <= 200
        or evidence["specialized_source"]["installation_source_profile"]
        != "OPEN; legacy writer debt explicitly baselined; no installation authorization"
    ):
        raise ValueError("Rehearsal evidence scope mismatch")


def prepare(private, read=read_file):
    if not SHA.fullmatch(private):
        raise ValueError("Invalid private commit")
    manifest_raw = read(private, "manifest.json")
    if digest(manifest_raw) != CANDIDATE_SHA256:
        raise ValueError("Rehearsal manifest identity drift")
    manifest = json.loads(manifest_raw)
    if (
        set(manifest) != {"schema_version", "package", "scope", "files"}
        or type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
        or manifest["package"] != PACKAGE
        or manifest["scope"] != SCOPE
        or not isinstance(manifest["files"], dict)
        or set(manifest["files"]) != set(FILES)
    ):
        raise ValueError("Rehearsal manifest contract mismatch")
    files = {name: read(private, name) for name in FILES}
    if any(digest(raw) != manifest["files"][name] for name, raw in files.items()):
        raise ValueError("Rehearsal artifact digest mismatch")
    validate_test_evidence(files["test-evidence.json"])
    forward = transaction_body(files["forward.sql"])
    inverse = transaction_body(files["rollback.sql"])
    pre = fragment(files["protected-shared-precondition.sql"])
    post = fragment(files["protected-shared-postcondition.sql"])
    verify_sql = fragment(files["verification.sql"])
    guard = fragment(files["protected-real-job-rehearsal-guard.sql"])
    real = fragment(files["protected-real-job-rehearsal.sql"])
    baseline = fragment(files["protected-real-job-rollback-readback.sql"])
    start = ("BEGIN;", pre, forward, verify_sql, post)
    return Prepared(
        inverse="\n".join((*start, inverse, post, "ROLLBACK;\n")),
        real_job="\n".join((*start, guard, real, post, "ROLLBACK;\n")),
        readback="\n".join(("BEGIN READ ONLY;", pre, baseline, post, "ROLLBACK;\n")),
    )


def validate_result(raw):
    result = json.loads(raw)
    if (
        not isinstance(result, dict)
        or set(result)
        != {"result", "elapsed_ms", "metrics", "models", "occurrence_attempts", "http_pending"}
        or result["result"] != "PASS_FULL_LEGACY_PRICE_JOB_REAL_CANONICAL_INPUTS"
        or type(result["elapsed_ms"]) not in (int, float)
        or not math.isfinite(result["elapsed_ms"])
        or not 0 < result["elapsed_ms"] < 115000
        or result["metrics"] != 18
        or result["models"] != 10
        or result["occurrence_attempts"] != 61
        or result["http_pending"] != 0
    ):
        raise ValueError("Real rehearsal result failed")
    return result["elapsed_ms"]
