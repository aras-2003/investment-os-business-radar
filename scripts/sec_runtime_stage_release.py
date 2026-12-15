"""Immutable SEC_RUNTIME_STAGE planner; never admit source transport."""

import json
from datetime import datetime

from scripts.candidate_private_preflight import FILES, read_file, verify_candidate
from scripts.release_evidence import SHA, digest, verify_main
from scripts.sec_stage_release import CRON_POST, CRON_PRE, REVIEWS, RehearsalPlan
from scripts.sec_stage_release import _forward_body, _readback

PACKAGE = "SEC_RUNTIME_STAGE"
SCOPE = "SEC_DISABLED_RUNTIME_STAGE_PRODUCTION_RELEASE_V1"
CANDIDATE_SHA256 = "e9e87dcafbcda3e346650d7fff0b242827be7f6d6dfce4658da9317c7c90353c"
REQUIRED_RESULTS = {
    "P03_DISABLED_RUNTIME_BINDING_PASS",
    "P03_BOUND_RUNTIME_POSITIVE_AND_HOLD_PASS",
    "P03_RUNTIME_CATALOG_PINS_DERIVED",
    "P03_RUNTIME_INPUT_BASELINE_PASS",
    "P03_RUNTIME_PACKAGE_ROUNDTRIP_PASS",
}
STATUS = "SEC_RUNTIME_INSTALLED_DISABLED"


def candidate_digest(commit):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid SEC runtime public commit")
    return CANDIDATE_SHA256


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or evidence["commit"] != commit
        or candidate != candidate_digest(commit)
        or evidence["candidate_sha256"] != candidate
        or not SHA.fullmatch(evidence["private_commit"])
        or evidence["project_ref"] != "tywxkbbrgjpiqzgzqqoy"
        or evidence["activation_allowed"] is not False
        or evidence["stage_scope"] != "RUNTIME_ONLY_DISABLED"
        or evidence["transport_hold"] is not True
        or evidence["retention_byte_cap"] != 0
        or type(evidence["retention_byte_cap"]) is not int
    ):
        raise ValueError("SEC runtime staging release identity")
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
        raise ValueError("SEC runtime staging review missing or stale")


def prepare(private, read=read_file):
    if not SHA.fullmatch(private):
        raise ValueError("Invalid SEC private commit")
    files = {name: read(PACKAGE, private, name) for name in (*FILES, "manifest.json")}

    def pinned_read(_package, _private, name):
        return files[name]

    if (
        digest(files["manifest.json"]) != CANDIDATE_SHA256
        or verify_candidate(PACKAGE, private, pinned_read) != CANDIDATE_SHA256
    ):
        raise ValueError("SEC runtime candidate identity drift")
    evidence = json.loads(files["test-evidence.json"])
    if (
        evidence.get("status") != "CANDIDATE_NOT_DEPLOYABLE"
        or not REQUIRED_RESULTS <= set(evidence.get("results", []))
        or not evidence.get("limitations")
    ):
        raise ValueError("SEC runtime qualification evidence mismatch")
    forward = _forward_body(files["forward.sql"])
    verification = _readback(files["verification.sql"])
    # Corrective is digest-checked but never executed by this planner.
    body = "BEGIN;\n" + CRON_PRE + forward + "\n" + verification + "\n" + CRON_POST
    readback = "BEGIN;\n" + CRON_PRE + verification + "\n" + CRON_POST + "ROLLBACK;\n"
    return RehearsalPlan(private, CANDIDATE_SHA256, body, readback)
