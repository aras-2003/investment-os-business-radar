"""Rehearse the exact private ETFIQ receipt verifier on synthetic temporary relations."""

import hashlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPENDENCIES = (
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
)


def verified_bytes(path, digest):
    raw = (ROOT / path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Unverified ETFIQ receipt verifier dependency")
    return raw


def run(cmd, ledger, raw, contract):
    """Single disposable psql session; no application or shared relation writes."""
    chunks = [verified_bytes(contract["dependency_fixture"], contract["dependency_fixture_sha256"])]
    for migration_id, path, digest in DEPENDENCIES:
        entries = [row for row in ledger["migrations"] if row["id"] == migration_id]
        if len(entries) != 1:
            raise ValueError("Missing or duplicate ETFIQ receipt verifier dependency")
        entry = entries[0]
        if entry["path"] != path or entry["sha256"] != digest or entry["status"] != "TEST_ONLY":
            raise ValueError("Unverified ETFIQ receipt verifier migration")
        chunks.append(verified_bytes(path, digest).replace(b"investment_os_internal.", b"pg_temp."))
    # Remap only the exact already hash-checked function to fixture relations.
    chunks.append(
        raw.replace(b"investment_os_internal.", b"pg_temp.").replace(b"public.", b"pg_temp.")
    )
    chunks.append(verified_bytes(contract["test"], contract["test_sha256"]))
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: ETFIQ exact receipt verifier, cutoff, identity, replay and private ACL")
