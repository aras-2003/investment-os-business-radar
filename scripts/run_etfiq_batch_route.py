"""Exact batch route composition on private temporary clones and synthetic HTTP."""

import hashlib
import json
import subprocess
from pathlib import Path

from scripts.check_control_runtime import PROFILES
from scripts.run_etfiq_page_finalizer import DEPENDENCIES as PAGE_DEPENDENCIES
from scripts.run_etfiq_prepare_response import remap
from scripts.run_etfiq_receipt_verifier import verified_bytes
from scripts.run_etfiq_reservation import CLONE

ROOT = Path(__file__).resolve().parents[1]

EXTRA = (
    ("BR-C-ETFIQ-PAGEFINAL-01", "bounded_etfiq_page_finalizer_v1"),
    ("BR-C-ETFIQ-FAILSCOPE-01", "bounded_etfiq_failure_scope_v1"),
    ("BR-C-ETFIQ-PROOF-01", "bounded_etfiq_page_transport_proof_v1"),
    ("BR-C-ETFIQ-FAILURE-01", "bounded_etfiq_failure_bind_v1"),
    ("BR-C-ETFIQ-FAILFINAL-01", "bounded_etfiq_failure_finalizer_v1"),
    ("BR-C-ETFIQ-RECEIPTSET-01", "bounded_etfiq_batch_receipts_v1"),
    ("BR-C-ETFIQ-ATTEMPT-01", "bounded_etfiq_failure_attempt_v1"),
    ("BR-C-ETFIQ-BATCHFINAL-01", "bounded_etfiq_batch_finalizer_v1"),
    ("BR-C-ETFIQ-AUDIT-01", "bounded_etfiq_batch_audit_v1"),
)


def admitted(ledger, migration_id, path, digest):
    entries = [row for row in ledger["migrations"] if row["id"] == migration_id]
    if len(entries) != 1:
        raise ValueError("Missing or duplicate ETFIQ route dependency")
    row = entries[0]
    if row["path"] != path or row["sha256"] != digest or row["status"] != "TEST_ONLY":
        raise ValueError("Unverified ETFIQ route dependency")
    return remap(verified_bytes(path, digest))


FAMILY_INPUTS = (
    (
        "tests/fixtures/p02_family_isolation_candidate.json",
        "91b8cbdcdf4645701208b668f7ae0e3585107084ad78debc4a77d8baf8d24b6f",
    ),
    (
        "tests/fixtures/p02_family_isolation_parser_doubles.sql",
        "94e4ace72f22602b9572de385ef119b478946de2b7fc18afbec8845d3e3f3855",
    ),
    (
        "tests/fixtures/p02_family_isolation_runtime.sql",
        "3f5cafbc3d2f2e2bc4dc33c3ac1a18e98914c6aad47e7dd7237e4254008afcb9",
    ),
)


def run_family_candidate(cmd, ledger, setup):
    """Supplemental draft qualification; not a registered migration."""
    manifest_raw, parsers, fixture = (verified_bytes(path, sha) for path, sha in FAMILY_INPUTS)
    manifest = json.loads(manifest_raw)
    entry = next(row for row in ledger["migrations"] if row["id"] == manifest["base_migration"])
    if (
        entry["path"] != manifest["path"]
        or entry["sha256"] != manifest["base_sha256"]
        or entry["status"] != "TEST_ONLY"
        or manifest["status"] != "TEST_ONLY_CANDIDATE_NOT_ADMITTED"
    ):
        raise ValueError("Unverified ETFIQ family predecessor")
    candidate = verified_bytes(entry["path"], entry["sha256"]).decode()
    for change in manifest["replacements"]:
        if candidate.count(change["anchor"]) != change["count"]:
            raise ValueError("ETFIQ family delta mismatch")
        candidate = candidate.replace(change["anchor"], change["replacement"])
    if hashlib.sha256(candidate.encode()).hexdigest() != manifest["candidate_sha256"]:
        raise ValueError("ETFIQ family candidate digest mismatch")
    token = b"__P02_STALE__"
    if fixture.count(token) != 1:
        raise ValueError("ETFIQ family case token mismatch")
    for case in (b"false", b"true"):
        chunks = [
            *setup,
            remap(candidate.encode()),
            parsers,
            fixture.replace(token, case),
            b"ROLLBACK TO SAVEPOINT etfiq_route_fixture; RELEASE SAVEPOINT etfiq_route_fixture;",
        ]
        subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: ETFIQ family candidate: 61 valid, 39 valid + 22 failed, replay and rollback")


def run(cmd, ledger, profile, successor=None):
    page = PROFILES["bounded_etfiq_page_finalizer_v1"]
    attempt = PROFILES["bounded_etfiq_failure_attempt_v1"]
    slot = PROFILES["bounded_treasury_warsaw_plan_v1"]
    chunks = [
        b"SAVEPOINT etfiq_route_fixture;",
        CLONE,
        verified_bytes(page["dependency_fixture"], page["dependency_fixture_sha256"]),
        verified_bytes(profile["dependency_fixture"], profile["dependency_fixture_sha256"]),
        remap(verified_bytes(slot["dependency_fixture"], slot["dependency_fixture_sha256"])),
        remap(verified_bytes(attempt["dependency_fixture"], attempt["dependency_fixture_sha256"])),
    ]
    for migration_id, path, digest in PAGE_DEPENDENCIES:
        chunks.append(admitted(ledger, migration_id, path, digest))
    for migration_id, name in EXTRA:
        dependency = PROFILES[name]
        chunks.append(admitted(ledger, migration_id, dependency["source"], dependency["sha256"]))
    chunks.append(remap(verified_bytes(profile["source"], profile["sha256"])))
    if successor is None:
        chunks.extend(
            [
                verified_bytes(profile["test"], profile["test_sha256"]),
                (ROOT / "tests/fixtures/p02_receipt_route_namespace.sql").read_bytes(),
            ]
        )
    else:
        for migration_id, name in (
            ("BR-C-ETFIQ-MANIFEST-01", "bounded_etfiq_manifest_v1"),
            ("BR-C-ETFIQ-PREPARE-02", "bounded_etfiq_prepare_response_v2"),
            ("BR-C-ETFIQ-PAGEFINAL-02", "bounded_etfiq_page_finalizer_v2"),
            ("BR-C-ETFIQ-FAILFINAL-02", "bounded_etfiq_failure_finalizer_v2"),
            ("BR-C-ETFIQ-ROUTE-02", "bounded_etfiq_batch_route_v2"),
            ("BR-C-ETFIQ-BATCHFINAL-02", "bounded_etfiq_batch_finalizer_v2"),
        ):
            dependency = PROFILES[name]
            chunks.append(
                admitted(ledger, migration_id, dependency["source"], dependency["sha256"])
            )
        family_setup = list(chunks)
        chunks.append(verified_bytes(successor["test"], successor["test_sha256"]))
    chunks.append(
        b"ROLLBACK TO SAVEPOINT etfiq_route_fixture; RELEASE SAVEPOINT etfiq_route_fixture;"
    )
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    if successor is None:
        print("PASS: ETFIQ exact route, page and batch composition, mixed failure and replay")
    else:
        print("PASS: ETFIQ 214 mixed-vintage targets, exact Silver, deferred queue and rollback")
        run_family_candidate(cmd, ledger, family_setup)
