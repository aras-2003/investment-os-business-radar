"""Exact private P07 scheduler source-local isolation package."""

import json
import re
from datetime import datetime
from typing import NamedTuple

from scripts.candidate_private_preflight import FILES, read_file, verify_candidate
from scripts.etfiq_recovery_rehearsal import fragment
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "P07_SOURCE_LOCAL_BUSY"
SCOPE = "P07_SOURCE_LOCAL_BUSY_V1"
CANDIDATE_SHA256 = "23768036bdada4b6fdbfbc309ebc4e1935c44776e8fb0d0cbbde6ad898975539"
REVIEWS = {"exact_source", "hosted_test", "shared_guards", "rollback"}


class Prepared(NamedTuple):
    baseline: str
    rehearsal: str
    install: str
    readback: str


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid public commit")
    raw = read(commit, "scripts/p07_source_local_busy_release.py").decode()
    if f'CANDIDATE_SHA256 = "{CANDIDATE_SHA256}"' not in raw:
        raise ValueError("P07 source identity drift")
    return CANDIDATE_SHA256


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or evidence["commit"] != commit
        or candidate != CANDIDATE_SHA256
        or evidence["candidate_sha256"] != candidate
        or not SHA.fullmatch(evidence["private_commit"])
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["source_local_busy_fix_allowed"] is not True
        or evidence["schedule_change_allowed"] is not False
        or evidence["permission_change_allowed"] is not False
        or evidence["source_rights_change_allowed"] is not False
        or evidence["sec_activation_allowed"] is not False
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
    test = proof["test"]
    if (
        proof["package"] != PACKAGE
        or proof["status"] != "CATALOG_REHEARSED_CANDIDATE"
        or proof["production_read_only_baseline"] != "PASS"
        or test["mock_checks_passed"] != 17
        or test["mock_checks_total"] != 17
        or any(
            test[key] != "PASS"
            for key in (
                "literal_roundtrip",
                "exact_predecessor",
                "exact_successor",
                "exact_inverse",
                "exact_locks",
                "outer_rollback",
                "postcheck",
            )
        )
        or test["acl_preserved"] is not True
        or test["environment_guard"] != "TEST_ADAPTED"
        or any(
            type(test[key]) is not int or test[key] != 0
            for key in (
                "active_crons",
                "pending",
                "http_pending",
                "provider_requests",
                "production_mutations",
            )
        )
    ):
        raise ValueError("P07 incomplete TEST qualification")


def read_only_baseline(forward):
    marker = "-- BEGIN MUTATION"
    if forward.count(marker) != 1:
        raise ValueError("P07 missing exact mutation boundary")
    baseline, _ = forward.split(marker)
    return fragment(baseline.encode())


def prepare(private, read=read_file):
    raw = read(PACKAGE, private, "manifest.json")
    if digest(raw) != CANDIDATE_SHA256:
        raise ValueError("P07 manifest drift")
    files = {name: read(PACKAGE, private, name) for name in FILES}
    artifacts = dict(files, **{"manifest.json": raw})
    if verify_candidate(PACKAGE, private, lambda _p, _s, name: artifacts[name]) != CANDIDATE_SHA256:
        raise ValueError("P07 artifact drift")
    validate_qualification(files["test-evidence.json"])
    forward = fragment(files["forward.sql"])
    inverse = fragment(files["rollback.sql"])
    readback = fragment(files["verification.sql"])
    baseline = read_only_baseline(forward)
    return Prepared(
        baseline="\n".join(("BEGIN READ ONLY;", baseline, "ROLLBACK;\n")),
        rehearsal="\n".join(("BEGIN;", forward, inverse, "ROLLBACK;\n")),
        install="\n".join(("BEGIN;", forward, "COMMIT;\n")),
        readback="\n".join(("BEGIN READ ONLY;", readback, "ROLLBACK;\n")),
    )
