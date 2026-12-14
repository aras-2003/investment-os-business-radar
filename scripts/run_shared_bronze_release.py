"""Rehearse the protected Bronze forward transaction in the offline CI container."""

import argparse
import json
import subprocess

from scripts.release_evidence import LEDGER, digest, read_commit_file
from scripts.shared_bronze_release import CATALOG, MIGRATIONS, PATHS, make_forward


def rehearsal_forward(commit, read_file=read_commit_file):
    """Offline-only rehearsal of frozen v4; never an authorized release artifact."""
    ledger = json.loads(read_file(commit, LEDGER))
    rows = [row for row in ledger["migrations"] if row["id"].startswith("BR-B-SHARED-")]
    ids = tuple(row["id"] for row in rows)
    admitted = (*MIGRATIONS, "BR-B-SHARED-05", "BR-B-SHARED-06")
    if ids not in (
        admitted,
        (*admitted, "BR-B-SHARED-07"),
        (*admitted, "BR-B-SHARED-07", "BR-B-SHARED-08"),
    ):
        return make_forward(commit, read_file)
    for version, candidate in enumerate(rows[len(MIGRATIONS) + 1 :], start=6):
        path = f"business-radar/bronze/shared/capture_schema_v{version}.sql"
        if (
            candidate.get("path") != path
            or candidate.get("status") != "TEST_ONLY"
            or candidate.get("depends_on") != [f"BR-B-SHARED-{version - 1:02d}"]
            or candidate.get("sha256") != digest(read_file(commit, path))
        ):
            raise ValueError(f"Unverified v{version} TEST successor")
    try:
        make_forward(commit, read_file)
    except ValueError as exc:
        if str(exc) != "Shared Bronze migration identity":
            raise
    else:
        raise ValueError("Create-only production builder admitted TEST successor")
    # Keep the actual release builder fail-closed. Rehearse only its historical
    # package in a disposable CI database, after independently testing successor DDL.
    ledger["migrations"] = [
        row
        for row in ledger["migrations"]
        if row["id"] not in {"BR-B-SHARED-06", "BR-B-SHARED-07", "BR-B-SHARED-08"}
    ]

    def frozen_read(sha, name):
        if name == LEDGER:
            return json.dumps(ledger).encode()
        return read_file(sha, name)

    return make_forward(commit, frozen_read)


def run(container):
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    subprocess.run(
        ["docker", "exec", container, "createdb", "-U", "postgres", "bronze_release_reference"],
        check=True,
        timeout=30,
    )
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1"]
    ref = cmd + ["-U", "postgres", "-d", "bronze_release_reference"]
    target = cmd + ["-U", "postgres", "-d", "postgres"]

    def sql(command, body):
        return subprocess.run(
            command, input=body, text=True, capture_output=True, check=True, timeout=30
        ).stdout.strip()

    sql(ref, "CREATE SCHEMA investment_os_internal;")
    for path in PATHS:
        sql(ref, read_commit_file(commit, path).decode())
    catalog = "SET search_path=pg_catalog;\n" + CATALOG + ";"
    expected = sql(ref, catalog)
    forward = rehearsal_forward(commit)
    absent = "SELECT to_regclass('investment_os_internal.br_bronze_capture_v1') IS NULL;"
    if sql(target, absent) != "t":
        raise ValueError("Synthetic Bronze target already exists")
    bad = target + ["-v", "expected_fingerprint=" + "0" * 64]
    failed = subprocess.run(
        bad, input=forward, text=True, capture_output=True, check=False, timeout=30
    )
    if failed.returncode == 0 or "SHARED_BRONZE_POSTCONDITION" not in failed.stderr:
        raise ValueError("Wrong catalog was not rejected")
    if sql(target, absent) != "t":
        raise ValueError("Failed package did not roll back")
    good = target + ["-v", f"expected_fingerprint={expected}"]
    sql(good, forward)
    if sql(target, catalog) != expected:
        raise ValueError("Installed shared catalog drift")
    repeated = subprocess.run(
        good, input=forward, text=True, capture_output=True, check=False, timeout=30
    )
    if repeated.returncode == 0 or "SHARED_BRONZE_TARGET_DRIFT" not in repeated.stderr:
        raise ValueError("Create-only replay was not rejected")
    if sql(target, catalog) != expected:
        raise ValueError("Replay changed the catalog")
    print("PASS: exact shared Bronze forward, wrong-hash rollback and create-only replay")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    run(parser.parse_args().container)
