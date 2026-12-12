"""Rehearse the protected Bronze forward transaction in the offline CI container."""

import argparse
import subprocess

from scripts.release_evidence import read_commit_file
from scripts.shared_bronze_release import CATALOG, PATHS, make_forward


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
    forward = make_forward(commit)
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
