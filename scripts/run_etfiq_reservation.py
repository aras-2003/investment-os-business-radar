"""ETFIQ reservation qualification on isolated, exact-schema temporary tables."""

import subprocess

from scripts.run_etfiq_prepare_response import remap
from scripts.run_etfiq_receipt_verifier import verified_bytes

DEPENDENCIES = (
    (
        "BR-C-RETRIEVAL-01",
        "business-radar/control-plane/audit/retrieval_event_schema_v1.sql",
        "2d42e626b04a5096de8106f5e9546a43ff608de193bf460aba54ad71fa9ba73d",
    ),
    (
        "BR-C-ETFIQ-GUARD-01",
        "business-radar/control-plane/audit/etfiq_terminal_guard_v1.sql",
        "59399e47ce0d76f20b7fa8d078378731bff9a5966b9a80d5d37145135a739257",
    ),
)
CLONE = b"""
CREATE TEMP TABLE br_bronze_capture_v1
(LIKE investment_os_internal.br_bronze_capture_v1 INCLUDING ALL) ON COMMIT DROP;
CREATE TEMP TABLE br_control_execution_v1
(LIKE investment_os_internal.br_control_execution_v1 INCLUDING ALL) ON COMMIT DROP;
"""


def run(cmd, ledger, profile):
    """Reuse the already verified v4 schema; no persistent trigger or app writes."""
    chunks = [CLONE]
    for migration_id, path, digest in DEPENDENCIES:
        entries = [row for row in ledger["migrations"] if row["id"] == migration_id]
        if len(entries) != 1:
            raise ValueError("Missing or duplicate ETFIQ reservation dependency")
        entry = entries[0]
        if entry["path"] != path or entry["sha256"] != digest or entry["status"] != "TEST_ONLY":
            raise ValueError("Unverified ETFIQ reservation dependency")
        chunks.append(remap(verified_bytes(path, digest)))
    chunks.append(
        verified_bytes(profile["dependency_fixture"], profile["dependency_fixture_sha256"])
    )
    chunks.append(remap(verified_bytes(profile["source"], profile["sha256"])))
    chunks.append(remap(verified_bytes(profile["test"], profile["test_sha256"])))
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: ETFIQ exact reservation, four pages, global collision, daily cap and rollback")
