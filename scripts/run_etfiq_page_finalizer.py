"""Exact page finalizer with admitted capture, writer and terminal guard."""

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
        "BR-S-ETFIQ-02",
        "business-radar/silver/etfiq/bind_capture_v1.sql",
        "4c34743e6dad9378eae5c698617b41cab8e1a02028362eb5d63d4b24584c175b",
    ),
    (
        "BR-C-ETFIQ-EVENTBIND-01",
        "business-radar/control-plane/audit/bind_etfiq_event_v1.sql",
        "ee9e2344bafe0ad8162c652b059ec8feba18f6a656c0e643d304885038d709c6",
    ),
    (
        "BR-S-ETFIQ-FACTMATCH-01",
        "business-radar/silver/etfiq/fact_matches_v1.sql",
        "23d10cc78ef41a0b09b8dedf9af18be2b63a8d851e4271a97218e4f32c18e7a7",
    ),
    (
        "BR-S-ETFIQ-RECEIPTNOTES-01",
        "business-radar/silver/etfiq/receipt_notes_v1.sql",
        "00d62871eef4d20525237ebadb58b67ca7a685f2fa683346dcbfff97b1f5de7f",
    ),
    (
        "BR-C-ETFIQ-PAGERECEIPT-01",
        "business-radar/control-plane/audit/bind_etfiq_page_receipt_v1.sql",
        "723080c3ff715d97fe78d6dfbeaae89e190df83a37544381effe37e76710efa6",
    ),
    (
        "BR-S-ETFIQ-VERIFYRECEIPTS-01",
        "business-radar/silver/etfiq/verify_receipts_v1.sql",
        "5596f1cf7179f8b71bc5e51f1e3d66c4157ae1ddeda8dda783323462f50cbdff",
    ),
    (
        "BR-C-ETFIQ-WRITE-01",
        "business-radar/control-plane/orchestration/write_etfiq_event_v1.sql",
        "63d5523313c9f95e3d3212f27dd1f0ab7950d948b9a26c9996a87e0080d0d792",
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
            raise ValueError("Missing or duplicate ETFIQ finalizer dependency")
        entry = entries[0]
        if entry["path"] != path or entry["sha256"] != digest or entry["status"] != "TEST_ONLY":
            raise ValueError("Unverified ETFIQ finalizer dependency")
        chunks.append(remap(verified_bytes(path, digest)))
    chunks.append(remap(verified_bytes(profile["source"], profile["sha256"])))
    chunks.append(verified_bytes(profile["test"], profile["test_sha256"]))
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: ETFIQ exact page finalizer, atomic event/fact/receipt/terminal state and replay")
