"""Rehearse each registered pure PL/pgSQL artifact in a disposable offline database."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from scripts.process_profiles import PURE_BATCH, plpgsql_paths

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "tests/fixtures/pure_plpgsql_profile.json"


def psql(container, database, sql):
    subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            container,
            "psql",
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            database,
        ],
        input=sql,
        text=True,
        check=True,
        timeout=30,
    )


def exercise(container, index, source, fixture, identity, dependencies=(), batch=False):
    """Install exact source bytes, independently check ACL, execute tracked test."""
    if not re.fullmatch(r"investment_os_internal\.[a-z_][a-z0-9_]*", identity):
        raise ValueError("Invalid pure profile identity")
    database = f"pure_profile_{index}"
    subprocess.run(
        ["docker", "exec", container, "createdb", "-U", "postgres", database],
        check=True,
        timeout=30,
    )
    try:
        schema, name = identity.split(".")
        psql(container, database, "CREATE SCHEMA investment_os_internal;")
        psql(
            container,
            database,
            "BEGIN;\nSET LOCAL statement_timeout = '10s';\n"
            + "\n".join(dependencies)
            + "\n"
            + source
            + "\nCOMMIT;",
        )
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
    IF f.provolatile <> 'i' OR f.prosecdef
       OR ({str(batch).lower()} AND pg_catalog.has_function_privilege('service_role', f.oid, 'EXECUTE'))
       OR pg_catalog.has_function_privilege('anon', f.oid, 'EXECUTE')
       OR pg_catalog.has_function_privilege('authenticated', f.oid, 'EXECUTE')
       OR EXISTS (
           SELECT 1 FROM pg_catalog.aclexplode(
               COALESCE(f.proacl, pg_catalog.acldefault('f', f.proowner))
           ) a WHERE a.grantee = 0 AND a.privilege_type = 'EXECUTE'
       ) THEN
        RAISE EXCEPTION 'Pure profile volatility or ACL mismatch';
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
        args.container, 0, sample["source"], sample["test"], sample["contract"]["implementation"]
    )
    ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
    contracts = plpgsql_paths(ledger)
    entries = {entry["path"]: entry for entry in ledger["migrations"]}
    by_id = {entry["id"]: entry for entry in ledger["migrations"]}

    def dependency_sources(entry):
        needed = set()

        def visit(item):
            for key in item["depends_on"]:
                dep = by_id[key]
                if dep["path"] not in contracts:
                    raise ValueError("Non-pure batch dependency")
                if key not in needed:
                    needed.add(key)
                    visit(dep)

        visit(entry)
        result = []
        for dep in ledger["migrations"]:
            if dep["id"] in needed:
                raw = (ROOT / dep["path"]).read_bytes()
                if hashlib.sha256(raw).hexdigest() != dep["sha256"]:
                    raise ValueError("Batch dependency digest mismatch")
                result.append(raw.decode("utf-8"))
        return result

    for index, (path, contract) in enumerate(contracts.items(), start=1):
        raw = (ROOT / path).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entries[path]["sha256"]:
            raise ValueError("Pure profile artifact digest mismatch")
        exercise(
            args.container,
            index,
            raw.decode("utf-8"),
            (ROOT / contract["test"]).read_text(),
            contract["implementation"],
            dependency_sources(entries[path]) if contract.get("test_profile") == PURE_BATCH else (),
            contract.get("test_profile") == PURE_BATCH,
        )
    print(
        f"PASS: pure PL/pgSQL sample and {len(contracts)} registered artifacts (isolated TEST only)"
    )


if __name__ == "__main__":
    main()
