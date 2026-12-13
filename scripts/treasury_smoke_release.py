"""Exact-main identity and private evidence for a single Treasury smoke."""

import re
from datetime import datetime

from scripts.release_evidence import SHA, verify_main
from scripts.treasury_smoke_candidate import candidate_digest as smoke_digest

PACKAGE = "TREASURY_SMOKE"
SCOPE = "TREASURY_ONE_SHOT_PRODUCTION_SMOKE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
REVIEWS = {
    "exact_main_artifact",
    "hosted_test_transport_and_bridge",
    "active_shared_scheduler_compatibility",
    "production_boundary",
    "source_scope_owner_authority",
    "one_shot_only",
}


def candidate_digest(commit):
    return smoke_digest(commit)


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
        or evidence["recurring_activation_allowed"] is not False
        or evidence["max_dispatches"] != 1
        or type(evidence["max_dispatches"]) is not int
        or any(
            not HEX.fullmatch(evidence[k])
            for k in ("bronze_catalog_sha256", "core_catalog_sha256", "legacy_catalog_sha256")
        )
    ):
        raise ValueError("Treasury smoke release identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Treasury smoke evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Treasury smoke private review references")
