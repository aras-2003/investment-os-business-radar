"""Exact trusted ETFIQ capture on isolated temporary dependencies."""

import subprocess

from scripts.run_etfiq_prepare_response import remap
from scripts.run_etfiq_receipt_verifier import verified_bytes
from scripts.run_etfiq_reservation import CLONE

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
    (
        "BR-B-ETFIQ-03",
        "business-radar/bronze/etfiq/store_computed_v1.sql",
        "cd85f24034c25233ddd067260761d325f544a42a370bf37c5af8d26c1e102fbb",
    ),
    (
        "BR-B-ETFIQ-04",
        "business-radar/bronze/etfiq/read_computed_v1.sql",
        "b82be32b8721fb180c5902a5336f1b5e3a1c001c4fa87b72c5ee7513befbb507",
    ),
    (
        "BR-C-ETFIQ-BATCHSCOPE-01",
        "business-radar/control-plane/audit/etfiq_batch_scope_v1.sql",
        "78b35d689a0a77904cd4fdeb5a3fb0d3bd3543d1ab946b88877cd491d2fffd95",
    ),
    (
        "BR-C-ETFIQ-PREPARE-01",
        "business-radar/control-plane/orchestration/prepare_etfiq_response_v1.sql",
        "b6119a4e3f15360c7f37ff60ab1b8a95c7325904df985f78b2d01a5fec4258da",
    ),
    (
        "BR-C-ETFIQ-RESERVE-01",
        "business-radar/control-plane/orchestration/reserve_etfiq_dispatch_v1.sql",
        "04d69da72c2255d5a71ef704848305da2af230cb13eff886515af0e3345306c5",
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
            raise ValueError("Missing or duplicate ETFIQ capture dependency")
        entry = entries[0]
        if entry["path"] != path or entry["sha256"] != digest or entry["status"] != "TEST_ONLY":
            raise ValueError("Unverified ETFIQ capture dependency")
        chunks.append(remap(verified_bytes(path, digest)))
    chunks.append(remap(verified_bytes(profile["source"], profile["sha256"])))
    chunks.append(verified_bytes(profile["test"], profile["test_sha256"]))
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: ETFIQ trusted capture and response event, replay and rollback")
