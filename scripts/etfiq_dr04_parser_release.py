"""Pin the private DR04 parser repair, preserving existing protected CD."""

import base64
import json
import re
from datetime import datetime
from typing import NamedTuple

from scripts.deploy_bls_cutover import private_api
from scripts.etfiq_recovery_rehearsal import fragment
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "ETFIQ_DR04_PARSER"
SCOPE = "ETFIQ_DR04_PARSER_PRODUCTION_REPAIR_V1"
CANDIDATE_SHA256 = "5affecaff7d5f39b5bbcd0c397ffd1c43a0e506913727cc4efb16d19ed8b73d2"
FILES = {
    "forward.sql",
    "inverse.sql",
    "protected-baseline.sql",
    "protected-idle.sql",
    "protected-shared.sql",
    "protected-verify.sql",
    "qualification.json",
    "score-proof.json",
    "writer-proof.json",
}
REVIEWS = {"exact_parser", "test_writer_binding", "shared_guard", "rollback"}


class Prepared(NamedTuple):
    baseline: str
    rehearsal: str
    install: str
    readback: str


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid public commit")
    raw = read(commit, "scripts/etfiq_dr04_parser_release.py").decode()
    if f'CANDIDATE_SHA256 = "{CANDIDATE_SHA256}"' not in raw:
        raise ValueError("DR04 source identity drift")
    return CANDIDATE_SHA256


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def read_file(private, name, fetch=private_api):
    if not SHA.fullmatch(private) or name not in FILES | {"manifest.json"}:
        raise ValueError("Invalid DR04 artifact")
    path = f"releases/packages/etfiq-recovery/wp2-fund-vintage-draft-v1/{name}"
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
        raise ValueError("Invalid DR04 artifact file")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("DR04 file size drift")
    return raw


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or evidence["commit"] != commit
        or candidate != CANDIDATE_SHA256
        or evidence["candidate_sha256"] != candidate
        or not SHA.fullmatch(evidence["private_commit"])
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["parser_install_allowed"] is not True
        or evidence["activation_allowed"] is not False
        or evidence["replay_allowed"] is not False
    ):
        raise ValueError("DR04 release identity")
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
        raise ValueError("Missing or stale DR04 review")


def prepare(private, read=read_file):
    raw = read(private, "manifest.json")
    if digest(raw) != CANDIDATE_SHA256:
        raise ValueError("DR04 manifest drift")
    manifest = json.loads(raw)
    if (
        set(manifest) != {"schema_version", "package", "scope", "files"}
        or type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
        or manifest["package"] != PACKAGE
        or manifest["scope"] != SCOPE
        or not isinstance(manifest["files"], dict)
        or set(manifest["files"]) != FILES
    ):
        raise ValueError("DR04 manifest contract")
    files = {name: read(private, name) for name in FILES}
    if any(digest(raw) != manifest["files"][name] for name, raw in files.items()):
        raise ValueError("DR04 artifact drift")
    # The immutable manifest binds hosted TEST proof; no raw vendor body is in Git.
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
