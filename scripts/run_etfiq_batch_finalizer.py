"""Exact ETFIQ batch finalizer; synthetic terminal receipts, no live transport."""

import subprocess

from scripts.check_control_runtime import PROFILES
from scripts.run_etfiq_receipt_verifier import verified_bytes

DEPENDENCIES = (
    ("BR-C-ETFIQ-BATCHSCOPE-01", "bounded_etfiq_batch_scope_v1"),
    ("BR-C-ETFIQ-RECEIPTSET-01", "bounded_etfiq_batch_receipts_v1"),
    ("BR-C-ETFIQ-ATTEMPT-01", "bounded_etfiq_failure_attempt_v1"),
    ("BR-C-ETFIQ-AUDIT-01", "bounded_etfiq_batch_audit_v1"),
    ("BR-C-ETFIQ-FAILURE-01", "bounded_etfiq_failure_bind_v1"),
    ("BR-C-ETFIQ-PROOF-01", "bounded_etfiq_page_transport_proof_v1"),
)


def run(cmd, ledger, profile):
    for migration_id, profile_name in DEPENDENCIES:
        entries = [row for row in ledger["migrations"] if row["id"] == migration_id]
        dependency = PROFILES[profile_name]
        if len(entries) != 1:
            raise ValueError("Missing or duplicate ETFIQ batch dependency")
        entry = entries[0]
        if (
            entry["path"] != dependency["source"]
            or entry["sha256"] != dependency["sha256"]
            or entry["status"] != "TEST_ONLY"
        ):
            raise ValueError("Unverified ETFIQ batch dependency")
        verified_bytes(dependency["source"], dependency["sha256"])
    attempt = PROFILES["bounded_etfiq_failure_attempt_v1"]
    slot = PROFILES["bounded_treasury_warsaw_plan_v1"]
    chunks = [
        b"SAVEPOINT etfiq_batch_finalizer_fixture;",
        verified_bytes(slot["dependency_fixture"], slot["dependency_fixture_sha256"]),
        verified_bytes(profile["dependency_fixture"], profile["dependency_fixture_sha256"]),
        verified_bytes(attempt["source"], attempt["sha256"]),
        verified_bytes(profile["source"], profile["sha256"]),
        verified_bytes(profile["test"], profile["test_sha256"]),
        b"ROLLBACK TO SAVEPOINT etfiq_batch_finalizer_fixture; "
        b"RELEASE SAVEPOINT etfiq_batch_finalizer_fixture;",
    ]
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: ETFIQ exact batch finalizer, disposition, audit, attempts and rollback")
