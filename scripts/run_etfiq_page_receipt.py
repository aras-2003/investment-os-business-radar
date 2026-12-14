"""Focused page receipt trigger rehearsal against admitted event/capture schema."""

import subprocess

from scripts.run_etfiq_receipt_verifier import DEPENDENCIES, verified_bytes


def run(cmd, ledger, profile):
    """Only temp application relations; actual event rows are isolated CI fixtures."""
    chunks = [verified_bytes(profile["dependency_fixture"], profile["dependency_fixture_sha256"])]
    for migration_id, path, digest in DEPENDENCIES:
        entries = [row for row in ledger["migrations"] if row["id"] == migration_id]
        if len(entries) != 1:
            raise ValueError("Missing or duplicate ETFIQ page receipt helper")
        entry = entries[0]
        if entry["path"] != path or entry["sha256"] != digest or entry["status"] != "TEST_ONLY":
            raise ValueError("Unverified ETFIQ page receipt helper")
        chunks.append(verified_bytes(path, digest).replace(b"investment_os_internal.", b"pg_temp."))
    raw = verified_bytes(profile["source"], profile["sha256"])
    raw = raw.replace(b"public.", b"pg_temp.").replace(b"radar_runtime.", b"pg_temp.")
    for name in (
        b"br_etfiq_bind_page_receipt_v1",
        b"br_silver_etfiq_fact_matches_v1",
        b"br_silver_etfiq_receipt_notes_v1",
    ):
        raw = raw.replace(b"investment_os_internal." + name, b"pg_temp." + name)
    chunks.append(raw)
    chunks.append(verified_bytes(profile["test"], profile["test_sha256"]))
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: ETFIQ exact page receipt trigger, saved/matched/failed, authority and ACL")
