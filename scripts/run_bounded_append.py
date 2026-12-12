"""Rehearse registered append-only functions in disposable offline PostgreSQL."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from scripts.process_profiles import append_paths
from scripts.run_pure_plpgsql import psql

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "tests/fixtures/bounded_append_profile.json"


def verify_fixture(contract):
    path = contract["dependency_fixture"]
    if not re.fullmatch(r"tests/fixtures/[a-z0-9_]+_dependencies\.sql", path):
        raise ValueError("Invalid isolated dependency fixture path")
    raw = (ROOT / path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != contract["dependency_fixture_sha256"]:
        raise ValueError("Dependency fixture digest mismatch")
    return raw.decode("utf-8")


def exercise(container, index, source, dependencies, fixture, identity):
    if not re.fullmatch(r"investment_os_internal\.[a-z_][a-z0-9_]*", identity):
        raise ValueError("Invalid publication identity")
    database = f"append_profile_{index}"
    subprocess.run(
        ["docker", "exec", container, "createdb", "-U", "postgres", database],
        check=True,
        timeout=30,
    )
    try:
        schema, name = identity.split(".")
        psql(container, database, dependencies)
        psql(container, database, "BEGIN;\n" + source + "\nCOMMIT;")
        psql(
            container,
            database,
            f"""
DO $verify$
DECLARE
    f record;
BEGIN
    SELECT p.* INTO STRICT f
    FROM pg_catalog.pg_proc p
    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = '{schema}' AND p.proname = '{name}';
    IF f.provolatile <> 'v' OR f.prosecdef
       OR pg_catalog.has_function_privilege('anon', f.oid, 'EXECUTE')
       OR pg_catalog.has_function_privilege('authenticated', f.oid, 'EXECUTE')
       OR pg_catalog.has_function_privilege('service_role', f.oid, 'EXECUTE')
       OR EXISTS (
           SELECT 1 FROM pg_catalog.aclexplode(
               COALESCE(f.proacl, pg_catalog.acldefault('f', f.proowner))
           ) a WHERE a.grantee = 0 AND a.privilege_type = 'EXECUTE'
       ) THEN
        RAISE EXCEPTION 'Append profile volatility or ACL mismatch';
    END IF;
END;
$verify$;
""",
        )
        psql(
            container,
            database,
            "BEGIN;\nSET LOCAL statement_timeout = '10s';\n" + fixture + "\nROLLBACK;",
        )
    finally:
        subprocess.run(
            ["docker", "exec", container, "dropdb", "-U", "postgres", database],
            check=True,
            timeout=30,
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    args = parser.parse_args()
    sample = json.loads(SAMPLE.read_text())
    exercise(
        args.container,
        0,
        sample["source"],
        sample["dependencies"],
        sample["test"],
        sample["contract"]["implementation"],
    )
    ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
    entries = {entry["path"]: entry for entry in ledger["migrations"]}
    contracts = append_paths(ledger)
    for index, (path, contract) in enumerate(contracts.items(), start=1):
        raw = (ROOT / path).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entries[path]["sha256"]:
            raise ValueError("Append artifact digest mismatch")
        exercise(
            args.container,
            index,
            raw.decode("utf-8"),
            verify_fixture(contract),
            (ROOT / contract["test"]).read_text(),
            contract["implementation"],
        )
    print(f"PASS: append sample and {len(contracts)} registered artifacts (isolated TEST only)")


if __name__ == "__main__":
    main()
