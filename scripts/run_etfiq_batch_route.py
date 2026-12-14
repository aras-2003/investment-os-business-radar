"""Exact batch route composition on private temporary clones and synthetic HTTP."""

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


def run(cmd, ledger, profile):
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
    chunks.extend(
        [
            remap(verified_bytes(profile["source"], profile["sha256"])),
            verified_bytes(profile["test"], profile["test_sha256"]),
            (ROOT / "tests/fixtures/p02_receipt_route_namespace.sql").read_bytes(),
            b"ROLLBACK TO SAVEPOINT etfiq_route_fixture; RELEASE SAVEPOINT etfiq_route_fixture;",
        ]
    )
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: ETFIQ exact route, page and batch composition, mixed failure and replay")
