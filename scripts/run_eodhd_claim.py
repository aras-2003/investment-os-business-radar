"""Isolated EODHD claim test on exact admitted schema and route."""

import hashlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPENDENCIES = (
    (
        "BR-C-SHARED-02",
        "business-radar/control-plane/audit/execution_schema_v1.sql",
        "3b3a6100a6a4f7698b37ec04508c473af746ef9a158cd26c9181842cdfac8f00",
    ),
    (
        "BR-C-SHARED-08",
        "business-radar/control-plane/audit/execution_schema_v2.sql",
        "096bde3ff6671301896514c04a3962fa01b31f1cd9914eed285bce2ed1698723",
    ),
    (
        "BR-C-SHARED-11",
        "business-radar/control-plane/audit/execution_schema_v3.sql",
        "1cd2b05e2e69f546ad232fe989cabbfe41676f4b22c352ea5b78c0068b7b281a",
    ),
    (
        "BR-C-SHARED-14",
        "business-radar/control-plane/audit/execution_schema_v4.sql",
        "0834d04e7e4595a812fe13d4d151b6f39b4f26c90d6b9f685309915389c3ef2a",
    ),
    (
        "BR-C-SHARED-03",
        "business-radar/control-plane/orchestration/claim_execution_v1.sql",
        "b597c95f622758fffa434bfe927f1176fb40f52b637e9e0a1713100a071be351",
    ),
    (
        "BR-B-EODHD-ROUTE-01",
        "business-radar/bronze/market-data/eodhd/approved_route_v1.sql",
        "232329ca4b764201059d1f4a4f235d698477323da5f4ca25d17d1818b209ca56",
    ),
)


def verified(path, digest):
    raw = (ROOT / path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Unverified EODHD claim dependency")
    return raw


def run(container, ledger, raw, contract, route):
    """Use a disposable database; never invoke real provider or quota."""
    chunks = [verified(route["dependency_fixture"], route["dependency_fixture_sha256"])]
    for key, path, digest in DEPENDENCIES:
        entries = [row for row in ledger["migrations"] if row["id"] == key]
        if len(entries) != 1:
            raise ValueError("Missing or duplicate EODHD claim dependency")
        entry = entries[0]
        if entry["path"] != path or entry["sha256"] != digest or entry["status"] != "TEST_ONLY":
            raise ValueError("Unverified EODHD claim dependency identity")
        chunks.append(verified(path, digest))
    chunks.extend(
        [
            verified(contract["dependency_fixture"], contract["dependency_fixture_sha256"]),
            raw,
            verified(contract["test"], contract["test_sha256"]),
        ]
    )
    db = "p01_eodhd_claim_admission"
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", db], check=True)
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db, "--single-transaction"]
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: EODHD claim, quota rollback, deadline and ACL (synthetic quota)")
