"""Exact private Treasury holiday parser and versioned Silver package."""

import json
import re
from datetime import datetime
from typing import NamedTuple

from scripts.candidate_private_preflight import FILES, read_file, verify_candidate
from scripts.etfiq_recovery_rehearsal import fragment
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "P05_TREASURY_HOLIDAY"
SCOPE = "P05_TREASURY_HOLIDAY_V1"
CANDIDATE_SHA256 = "76e2a77d5b8ab5de5cc4410e26fe67ff8e368f92b7af85cec5da48e100212ab2"
REVIEWS = {"exact_source", "hosted_test", "shared_guards", "rollback"}


class Prepared(NamedTuple):
    baseline: str
    rehearsal: str
    install: str
    readback: str


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid public commit")
    raw = read(commit, "scripts/p05_treasury_holiday_release.py").decode()
    if f'CANDIDATE_SHA256 = "{CANDIDATE_SHA256}"' not in raw:
        raise ValueError("P05 source identity drift")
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
        or evidence["treasury_holiday_parser_allowed"] is not True
        or evidence["schedule_change_allowed"] is not False
        or evidence["permission_change_allowed"] is not False
        or evidence["source_rights_change_allowed"] is not False
        or evidence["sec_activation_allowed"] is not False
        or evidence["gold_change_allowed"] is not False
        or evidence["provider_limit_change_allowed"] is not False
        or evidence["replay_allowed"] is not False
    ):
        raise ValueError("P05 release identity")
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
        raise ValueError("Missing or stale P05 review")


def validate_qualification(raw):
    proof = json.loads(raw)
    test = proof["test"]
    if (
        proof["package"] != PACKAGE
        or proof["status"] != "CATALOG_REHEARSED_CANDIDATE"
        or proof["production_read_only_baseline"] != "PASS"
        or test["environment_guard"] != "TEST_ADAPTED_TEMP"
        or any(
            type(test[key]) is not int or test[key] != expected
            for key, expected in {
                "component_checks_passed": 44,
                "component_checks_total": 44,
                "bound_checks_passed": 6,
                "bound_checks_total": 6,
                "populated_test_rows": 28,
                "active_crons": 0,
                "pending": 0,
                "http_pending": 0,
                "provider_requests": 0,
                "production_mutations": 0,
            }.items()
        )
        or any(
            test[key] != "PASS"
            for key in (
                "literal_original_inverse",
                "formatted_forward",
                "formatted_inverse",
                "exact_predecessor",
                "exact_successor",
                "locks",
                "outer_rollback",
                "postcheck",
            )
        )
        or test["acl_preserved"] is not True
        or type(test["max_source_line"]) is not int
        or not 1 <= test["max_source_line"] <= 120
        or type(proof["prod_existing_rows_checked"]) is not int
        or proof["prod_existing_rows_checked"] < 1
        or type(proof["prod_existing_rows_rejected"]) is not int
        or proof["prod_existing_rows_rejected"] != 0
    ):
        raise ValueError("P05 incomplete TEST qualification")


def read_only_baseline(forward):
    marker = "-- BEGIN MUTATION"
    if forward.count(marker) != 1:
        raise ValueError("P05 missing exact mutation boundary")
    baseline, _ = forward.split(marker)
    return fragment(baseline.encode())


def prepare(private, read=read_file):
    raw = read(PACKAGE, private, "manifest.json")
    if digest(raw) != CANDIDATE_SHA256:
        raise ValueError("P05 manifest drift")
    files = {name: read(PACKAGE, private, name) for name in FILES}
    artifacts = dict(files, **{"manifest.json": raw})
    if verify_candidate(PACKAGE, private, lambda _p, _s, name: artifacts[name]) != CANDIDATE_SHA256:
        raise ValueError("P05 artifact drift")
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
