"""Atomic writer composition on exact admitted event, trigger and verifier."""

import subprocess

from scripts.run_etfiq_receipt_verifier import DEPENDENCIES, verified_bytes

WRITER_DEPENDENCIES = DEPENDENCIES + (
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
)


def remap(raw):
    """Only application tables and the exact composed functions become temporary."""
    raw = raw.replace(b"public.", b"pg_temp.").replace(b"radar_runtime.", b"pg_temp.")
    for name in (
        b"br_etfiq_bind_page_receipt_v1",
        b"br_silver_etfiq_fact_matches_v1",
        b"br_silver_etfiq_receipt_notes_v1",
        b"br_silver_etfiq_verify_receipts_v1",
        b"br_silver_etfiq_write_event_v1",
    ):
        raw = raw.replace(b"investment_os_internal." + name, b"pg_temp." + name)
    return raw


def run(cmd, ledger, profile):
    """Single disposable psql session, using actual admitted event/guard."""
    chunks = [verified_bytes(profile["dependency_fixture"], profile["dependency_fixture_sha256"])]
    for migration_id, path, digest in WRITER_DEPENDENCIES:
        entries = [row for row in ledger["migrations"] if row["id"] == migration_id]
        if len(entries) != 1:
            raise ValueError("Missing or duplicate ETFIQ writer dependency")
        entry = entries[0]
        if entry["path"] != path or entry["sha256"] != digest or entry["status"] != "TEST_ONLY":
            raise ValueError("Unverified ETFIQ writer dependency")
        chunks.append(remap(verified_bytes(path, digest)))
    chunks.append(remap(verified_bytes(profile["source"], profile["sha256"])))
    chunks.append(verified_bytes(profile["test"], profile["test_sha256"]))
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: ETFIQ exact atomic writer, real trigger/verifier, rollback and terminal replay")
