"""Execute exact registered Bronze schema in an isolated disposable database."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from scripts.check_bronze_schema import EXPECTED_BY_PROFILE, schema_paths, schema_profile_valid
from scripts.check_control_claim import SHA256, claim_paths, claim_profile_valid
from scripts.run_control_claim import concurrent_claim

ROOT = Path(__file__).resolve().parents[1]


def run(container):
    ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
    schemas = schema_paths(ledger)
    if not schemas:
        return
    db = "bronze_schema_admission"
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", db], check=True)
    cmd = [
        "docker",
        "exec",
        "-i",
        container,
        "psql",
        "-X",
        "-v",
        "ON_ERROR_STOP=1",
        "--single-transaction",
        "-U",
        "postgres",
        "-d",
        db,
    ]
    subprocess.run(cmd, input=b"CREATE SCHEMA investment_os_internal;", check=True)
    for path, contract in schemas.items():
        entry = next(row for row in ledger["migrations"] if row["path"] == path)
        raw = (ROOT / path).read_bytes()
        if (
            hashlib.sha256(raw).hexdigest() != entry["sha256"]
            or raw.decode() != EXPECTED_BY_PROFILE[contract["test_profile"]]
            or not schema_profile_valid(contract)
        ):
            raise ValueError("Unverified Bronze schema bytes")
        subprocess.run(cmd, input=raw, check=True)
        subprocess.run(cmd, input=(ROOT / contract["test"]).read_bytes(), check=True)
        print("PASS: exact registered Bronze schema, constraints and target ACL rehearsal")
    for path, contract in claim_paths(ledger).items():
        entry = next(row for row in ledger["migrations"] if row["path"] == path)
        raw = (ROOT / path).read_bytes()
        if (
            hashlib.sha256(raw).hexdigest() != entry["sha256"]
            or entry["sha256"] != SHA256
            or not claim_profile_valid(contract)
        ):
            raise ValueError("Unverified control claim bytes")
        subprocess.run(cmd, input=raw, check=True, timeout=30)
        subprocess.run(cmd, input=(ROOT / contract["test"]).read_bytes(), check=True, timeout=30)
        concurrent_claim(cmd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    run(parser.parse_args().container)
