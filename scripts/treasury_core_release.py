"""Exact public disabled-core identity and private evidence contract."""

import re
from datetime import datetime

from scripts.release_evidence import SHA, digest, verify_main
from scripts.treasury_core_candidate import make_forward

PACKAGE = "TREASURY"
SCOPE = "TREASURY_DISABLED_CORE_PRODUCTION_RELEASE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
REVIEWS = {
    "exact_main_artifact",
    "isolated_package_rollback",
    "target_bronze_catalog_parity",
    "target_absence_and_security",
    "application_release_admission",
}


def candidate_digest(commit):
    return digest(make_forward(commit).encode())


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or not SHA.fullmatch(commit)
        or evidence["commit"] != commit
        or not HEX.fullmatch(candidate)
        or evidence["candidate_sha256"] != candidate
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or not HEX.fullmatch(evidence["test_catalog_sha256"])
    ):
        raise ValueError("Treasury disabled-core release identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Treasury evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Treasury private review references")
