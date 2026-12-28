"""Exact private P07 dispatch manifest package, not admitted to protected CD yet."""

import json
import re
from datetime import datetime
from typing import NamedTuple

from scripts.candidate_private_preflight import FILES, read_file, verify_candidate
from scripts.etfiq_recovery_rehearsal import fragment
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "P07_DISPATCH_GLOBAL_MANIFEST"
SCOPE = "P07_DISPATCH_GLOBAL_MANIFEST_V1"
CANDIDATE_SHA256 = "7015bd02bafaa3096ae296687c96e325d1f6f90aca182214ee5a683e82317744"
REVIEWS = {"exact_source", "authorization_lineage", "shared_guards", "rollback"}


class Prepared(NamedTuple):
    baseline: str
    rehearsal: str
    install: str
    readback: str


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid public commit")
    raw = read(commit, "scripts/p07_dispatch_global_manifest_release.py").decode()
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
        or evidence["manifest_install_allowed"] is not True
        or evidence["scheduler_change_allowed"] is not False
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
    tests = proof["test"]
    literal = tests["literal_roundtrip"]
    post = literal["postcheck"]
    if (
        proof["package"] != PACKAGE
        or proof["status"] != "CATALOG_REHEARSED_NOT_DEPLOYABLE"
        or tests["result"] != "PASS"
        or tests["manifests"] != 5
        or tests["controls"] != 5
        or tests["mock_http"] != 6
        or tests["routes"] != 5
        or literal["result"] != "PASS"
        or literal["exact_forward_rollback_bodies"] is not True
        or literal["transactional_predecessor_catalog_parity"] is not True
        or literal["production_cluster_pin_replaced_with_test"] is not True
        or literal["rollback_restores_predecessor_hashes"] != "5/5 PASS"
        or literal["synthetic_manifest_retained"] != 1
        or literal["outer_rollback"] != "PASS"
        or literal["provider_requests"] != 0
        or literal["production_mutations"] != 0
        or post["initial_fingerprint_restored"] is not True
        or post["pending"] != 0
        or post["active_crons"] != 0
        or post["http_pending"] != 0
        or post["manifest_present"] is not False
    ):
        raise ValueError("P07 incomplete TEST qualification")


def transaction_body(raw):
    sql = raw.decode("utf-8").strip()
    _, delimiter, body = sql.partition("BEGIN;")
    if not delimiter or not body.endswith("COMMIT;"):
        raise ValueError("Unexpected outer transaction")
    return fragment(body[: -len("COMMIT;")].encode())


def read_only_baseline(forward):
    guard, delimiter, _ = forward.partition("END $p07$;")
    if not delimiter or "DO $p07$ BEGIN" not in guard:
        raise ValueError("P07 baseline guard missing")
    prefixes = (
        " IF NOT pg_try_advisory_xact_lock(",
        " IF EXISTS(SELECT 1 FROM unnest(ARRAY[",
        " LOCK TABLE ",
    )
    lines = guard.splitlines()
    for prefix in prefixes:
        if sum(line.startswith(prefix) for line in lines) != 1:
            raise ValueError("Unexpected P07 lock guard")
    return "\n".join(line for line in lines if not line.startswith(prefixes)) + delimiter


def prepare(private, read=read_file):
    raw = read(PACKAGE, private, "manifest.json")
    if digest(raw) != CANDIDATE_SHA256:
        raise ValueError("P07 manifest drift")
    files = {name: read(PACKAGE, private, name) for name in FILES}
    artifacts = dict(files, **{"manifest.json": raw})
    if (
        verify_candidate(PACKAGE, private, lambda _p, _s, name: artifacts[name])
        != CANDIDATE_SHA256
    ):
        raise ValueError("P07 artifact drift")
    validate_qualification(files["test-evidence.json"])
    forward = transaction_body(files["forward.sql"])
    inverse = transaction_body(files["rollback.sql"])
    readback = fragment(files["verification.sql"])
    baseline = read_only_baseline(forward)
    return Prepared(
        baseline="\n".join(("BEGIN READ ONLY;", baseline, "ROLLBACK;\n")),
        rehearsal="\n".join(("BEGIN;", forward, inverse, "ROLLBACK;\n")),
        install="\n".join(("BEGIN;", forward, "COMMIT;\n")),
        readback="\n".join(("BEGIN READ ONLY;", readback, "ROLLBACK;\n")),
    )
