"""Pinned, reviewed-by-release Shared Finalizer core identity; no dynamic SQL admission."""

import json
import re
from datetime import datetime

from scripts.candidate_private_preflight import read_file, verify_candidate
from scripts.release_evidence import SHA, digest, verify_main

PACKAGE = "SHARED_FINALIZER"
CANDIDATE_SHA256 = "59e31b55f6451b374e59aa96d2c504cc9bdc3653abec3707b8cdef547ac47314"
DEPENDENCIES_SHA256 = "5d37bae1786b29dde72592338393870eea7c97ca7083e8cf0778cd46192f2d2c"
REVIEWS = {
    "exact_artifact_and_test_rehearsal",
    "dependency_and_consumer_parity",
    "historical_linkage_and_rollback",
    "runtime_and_scheduler_unchanged",
    "application_release_admission",
}


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return CANDIDATE_SHA256


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != "SHARED_FINALIZER_PRODUCTION_RELEASE_V1"
        or not SHA.fullmatch(commit)
        or evidence["commit"] != commit
        or candidate != CANDIDATE_SHA256
        or evidence["candidate_sha256"] != candidate
        or not SHA.fullmatch(evidence["private_commit"])
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
    ):
        raise ValueError("Shared Finalizer evidence identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Shared Finalizer evidence freshness")
    reviews = evidence["reviews"]
    if not isinstance(reviews, dict) or set(reviews) != REVIEWS or not all(
        isinstance(value, str) and value.strip() for value in reviews.values()
    ):
        raise ValueError("Shared Finalizer review references")
    deps = evidence["dependencies"]
    if not isinstance(deps, dict) or len(deps) != 7:
        raise ValueError("Shared Finalizer dependency inventory")
    if digest(json.dumps(deps, sort_keys=True, separators=(",", ":")).encode()) != (
        DEPENDENCIES_SHA256
    ):
        raise ValueError("Shared Finalizer dependency baseline drift")
    if not isinstance(evidence["rulesets"], dict):
        raise ValueError("Shared Finalizer ruleset review")


def prepare(private, read=read_file):
    # Read each file once; execute only the same forward bytes whose manifest was pinned
    # by the public main release code. Private registry data cannot select new SQL.
    files = {}

    def capture(package, revision, filename):
        raw = read(package, revision, filename)
        files[filename] = raw
        return raw

    if verify_candidate(PACKAGE, private, capture) != CANDIDATE_SHA256:
        raise ValueError("Shared Finalizer unpinned candidate")
    return files["forward.sql"].decode(), files["verification.sql"].decode()
