"""Bounded historical BLS Bronze replay; private bytes are data, never code."""

import base64
import json
import re
from datetime import datetime

from scripts.bls_history_candidate import MAX_BYTES, SCOPE, URL, make_candidate, request_plan
from scripts.release_evidence import SHA, digest, read_commit_file

SPEC = "architecture/bls-history-replay.json"
PREFIX = "releases/evidence/bls/history/2026-12-12/"
HEX = re.compile(r"[0-9a-f]{64}")
TABLE = "investment_os_internal.br_bronze_capture_v1"
PROFILE = "BLS_EMP_HISTORY_V1"
REVIEWS = {"immutable_source", "test_replay", "production_catalog", "scope_and_release"}
SOURCES = (
    SPEC,
    "scripts/bls_history_candidate.py",
    "scripts/bls_history_replay.py",
    "scripts/bls_history_replay_sql.py",
    "scripts/deploy_bls_history.py",
    "scripts/shared_bronze_release.py",
)


def candidate_digest(commit, read_file=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid public commit")
    hashes = {path: digest(read_file(commit, path)) for path in SOURCES}
    return digest(json.dumps(hashes, sort_keys=True).encode())


def verify(repo, commit, run_id):
    from scripts.release_evidence import verify_main

    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def read_private(commit, name, fetch):
    if not SHA.fullmatch(commit) or name not in {
        "capture-manifest.json",
        "capture-24.json",
        "capture-25.json",
        "capture-26.json",
    }:
        raise ValueError("Unexpected capture path")
    path = PREFIX + name
    row = fetch(f"contents/{path}?ref={commit}")
    if (
        row.get("type") != "file"
        or row.get("path") != path
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= MAX_BYTES
        or not isinstance(row.get("content"), str)
        or len(row["content"]) > 2 * MAX_BYTES
    ):
        raise ValueError("Unexpected private capture metadata")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("Private capture length mismatch")
    return raw


def load_captures(spec, fetch):
    from scripts.deploy_bls_cutover import PRIVATE

    revision = spec["capture_commit"]
    repo = fetch("")
    if repo.get("full_name") != PRIVATE or repo.get("private") is not True:
        raise ValueError("Private capture repository identity")
    manifest = json.loads(read_private(revision, "capture-manifest.json", fetch))
    if (
        spec["schema_version"] != 1
        or spec["scope"] != SCOPE
        or manifest["schema_version"] != 1
        or manifest["scope"] != SCOPE
        or manifest["source_url"] != URL
        or manifest["point_in_time"] is not False
        or manifest["canonical_ingest_authorized"] is not False
        or manifest["response_encoding"] != "pg_net decoded UTF-8 content, no wire compression"
        or len(manifest["rows"]) != 3
        or [row["id"] for row in spec["captures"]] != [24, 25, 26]
    ):
        raise ValueError("Capture manifest scope")
    captures = []
    for expected, row, plan in zip(spec["captures"], manifest["rows"], request_plan(), strict=True):
        name = f"capture-{expected['id']}.json"
        if (
            row["id"] != expected["id"]
            or row["body_path"] != PREFIX + name
            or row["request"] != plan
            or row["status_code"] != 200
            or row["content_type"] != "application/json"
            or row["timed_out"] is not False
            or row["error_msg"] is not None
            or row["created"] != spec["retrieved_at"]
            or row["requested_at"] != spec["requested_at"]
            or row["size"] != expected["bytes"]
            or row["sha256"] != expected["sha256"]
            or not HEX.fullmatch(expected["sha256"])
        ):
            raise ValueError("Capture identity mismatch")
        raw = read_private(revision, name, fetch)
        if len(raw) != expected["bytes"] or digest(raw) != expected["sha256"]:
            raise ValueError("Capture digest mismatch")
        captures.append((raw, row["created"]))
    result = make_candidate(captures)
    if (
        len(result["observations"]) != spec["expected_observations"]
        or len(result["documented_gaps"]) != spec["expected_gaps"]
        or result["point_in_time"] is not False
        or result["canonical_ingest_authorized"] is not False
    ):
        raise ValueError("Historical normalization mismatch")
    return captures, result


def validate_evidence(evidence, commit, candidate, now, spec):
    if (
        evidence["scope"] != "BLS_HISTORY_PRODUCTION_RELEASE_V1"
        or evidence["commit"] != commit
        or evidence["candidate_sha256"] != candidate
        or evidence["capture_commit"] != spec["capture_commit"]
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or not HEX.fullmatch(evidence["test_catalog_sha256"])
    ):
        raise ValueError("BLS history evidence identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("BLS history evidence freshness")
    reviews = evidence["reviews"]
    if set(reviews) != REVIEWS or not all(
        isinstance(value, str) and value.strip() for value in reviews.values()
    ):
        raise ValueError("BLS history reviews")
