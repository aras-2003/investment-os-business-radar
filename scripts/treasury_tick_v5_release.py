"""Exact protected activation evidence; no standalone production authority."""

from scripts import treasury_silver_release as silver
from scripts.release_evidence import verify_main
from scripts.treasury_finalizer_v3_release import SETTINGS
from scripts.treasury_tick_v3_release_candidate import (
    candidate_digest,
    make_forward,
    make_readback,
)

PACKAGE = "TREASURY_TICK_V5_ACTIVATION"
SCOPE = "TREASURY_TICK_V5_ACTIVATION_PRODUCTION_RELEASE_V1"
REVIEWS = silver.REVIEWS | {"committed_reversal", "route_and_scheduler_parity"}


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    reviews = evidence["reviews"]
    if (
        evidence["scope"] != SCOPE
        or evidence["activation_allowed"] is not True
        or not silver.HEX.fullmatch(evidence["event_catalog_sha256"])
        or not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
    ):
        raise ValueError("Treasury tick activation evidence identity")
    silver.validate_evidence(
        evidence
        | {
            "scope": silver.SCOPE,
            "reviews": {key: reviews[key] for key in silver.REVIEWS},
        },
        commit,
        candidate,
        now,
    )


__all__ = [
    "PACKAGE",
    "REVIEWS",
    "SCOPE",
    "SETTINGS",
    "candidate_digest",
    "make_forward",
    "make_readback",
    "validate_evidence",
    "verify",
]
