"""Exact ETFIQ transport adapter; synthetic parser doubles, no HTTP."""

import subprocess

from scripts.run_etfiq_receipt_verifier import verified_bytes

DEPENDENCIES = (
    (
        "BR-B-ETFIQ-01",
        "business-radar/bronze/etfiq/response_evidence_v1.sql",
        "7b5c9c001e0909a777d6ee509f1d294a7b98b2210fdaf3f202e3321fae3be2c7",
    ),
    (
        "BR-B-ETFIQ-02",
        "business-radar/bronze/etfiq/computed_capture_v1.sql",
        "f450221d55f3660cecbf1199cea6d362b06d5bbeaf9b7fe1e878be9a84caefe6",
    ),
    (
        "BR-S-ETFIQ-01",
        "business-radar/silver/etfiq/project_v1.sql",
        "ee882c8c7f1822e7f0903afdbaadf82211545f5a3c50b7b5378a92862accf8ab",
    ),
)


def remap(raw):
    for namespace in (b"investment_os_internal.", b"radar_runtime.", b"public.", b"net."):
        raw = raw.replace(namespace, b"pg_temp.")
    return raw


def run(cmd, ledger, profile):
    chunks = [verified_bytes(profile["dependency_fixture"], profile["dependency_fixture_sha256"])]
    for migration_id, path, digest in DEPENDENCIES:
        entries = [row for row in ledger["migrations"] if row["id"] == migration_id]
        if len(entries) != 1:
            raise ValueError("Missing or duplicate ETFIQ prepare dependency")
        entry = entries[0]
        if entry["path"] != path or entry["sha256"] != digest or entry["status"] != "TEST_ONLY":
            raise ValueError("Unverified ETFIQ prepare dependency")
        chunks.append(remap(verified_bytes(path, digest)))
    chunks.append(remap(verified_bytes(profile["source"], profile["sha256"])))
    chunks.append(verified_bytes(profile["test"], profile["test_sha256"]))
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print(
        "PASS: ETFIQ exact transport adapter, hard deadline, authority and ACL; synthetic parsers"
    )
