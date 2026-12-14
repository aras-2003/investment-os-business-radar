"""Exact transport failure finalizer; no committed capture or fact writes."""

import subprocess

from scripts.run_etfiq_prepare_response import remap
from scripts.run_etfiq_receipt_verifier import verified_bytes
from scripts.run_etfiq_reservation import CLONE
from scripts.run_etfiq_trusted_capture import DEPENDENCIES as CAPTURE_DEPENDENCIES

DEPENDENCIES = CAPTURE_DEPENDENCIES + (
    (
        "BR-C-ETFIQ-CAPTURE-01",
        "business-radar/control-plane/orchestration/capture_etfiq_reserved_v1.sql",
        "b7dfbbbe5a20b3b0ac444dc480d85c916be07ec37a1f091ca186c524f2579d6b",
    ),
    (
        "BR-C-ETFIQ-FAILSCOPE-01",
        "business-radar/control-plane/audit/etfiq_failure_scope_v1.sql",
        "80128dbb540fb7c0d5eec936197ad81f3766fb39b83f4159c92e361d67277210",
    ),
    (
        "BR-C-ETFIQ-PROOF-01",
        "business-radar/control-plane/audit/etfiq_page_transport_proof_v1.sql",
        "13ea38391ac16dc8aeb8293e01c7bebeec785116445831d8333637a3a7798aac",
    ),
    (
        "BR-C-ETFIQ-FAILURE-01",
        "business-radar/control-plane/audit/bind_etfiq_transport_failure_v1.sql",
        "6e09839b9bb00da27274d8160edcff432a0117a047f75f7bdbaebed034fc0c71",
    ),
)


def run(cmd, ledger, profile):
    chunks = [
        CLONE,
        verified_bytes(profile["dependency_fixture"], profile["dependency_fixture_sha256"]),
    ]
    for migration_id, path, digest in DEPENDENCIES:
        entries = [row for row in ledger["migrations"] if row["id"] == migration_id]
        if len(entries) != 1:
            raise ValueError("Missing or duplicate ETFIQ failure finalizer dependency")
        entry = entries[0]
        if entry["path"] != path or entry["sha256"] != digest or entry["status"] != "TEST_ONLY":
            raise ValueError("Unverified ETFIQ failure finalizer dependency")
        chunks.append(remap(verified_bytes(path, digest)))
    chunks.append(remap(verified_bytes(profile["source"], profile["sha256"])))
    chunks.append(verified_bytes(profile["test"], profile["test_sha256"]))
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: ETFIQ exact transport failure finalizer, bound receipts and no invented evidence")
