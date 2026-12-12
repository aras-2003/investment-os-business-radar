"""Offline BLS current Bronze and Silver qualification; never deploy or fetch."""

import argparse
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    args = parser.parse_args()
    cmd = ["docker", "exec", "-i", args.container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", "postgres"]
    paths = (
        "scripts/templates/bls_current_scope_candidate.sql.in",
        "scripts/templates/bls_current_parser_candidate.sql.in",
        "scripts/templates/bls_current_capture_candidate.sql.in",
        "scripts/templates/bls_current_parity.sql.in",
        "scripts/templates/bls_current_capture_parity.sql.in",
    )
    source = "\n".join(Path(p).read_text() for p in paths)
    subprocess.run(
        cmd,
        input="BEGIN; SET LOCAL statement_timeout='60s';\n" + source + "\nROLLBACK;",
        text=True,
        check=True,
        timeout=90,
    )
    print("PASS: BLS current Bronze candidate (rollback-only, no provider request)")
    database = "bls_current_silver"
    subprocess.run(
        ["docker", "exec", args.container, "createdb", "-U", "postgres", database],
        check=True,
        timeout=30,
    )
    try:
        paths = (
            "business-radar/bronze/shared/capture_schema_v1.sql",
            "business-radar/bronze/shared/capture_schema_v2.sql",
            "business-radar/bronze/shared/capture_schema_v3.sql",
            "business-radar/bronze/shared/capture_schema_v4.sql",
            "business-radar/control-plane/audit/execution_schema_v1.sql",
            "scripts/templates/bls_current_scope_candidate.sql.in",
            "scripts/templates/bls_current_parser_candidate.sql.in",
            "scripts/templates/bls_current_capture_candidate.sql.in",
            "scripts/templates/bls_current_silver_dependencies.sql.in",
            "scripts/templates/bls_current_silver_candidate.sql.in",
            "scripts/templates/bls_current_silver_parity.sql.in",
            "scripts/templates/bls_current_append_plan.sql.in",
            "scripts/templates/bls_current_append_plan_parity.sql.in",
            "scripts/templates/bls_current_atomic_publication_fixture.sql.in",
        )
        source = "CREATE SCHEMA investment_os_internal;\n" + "\n".join(
            Path(p).read_text() for p in paths
        )
        subprocess.run(
            [*cmd[:-1], database],
            input="BEGIN; SET LOCAL statement_timeout='60s';\n" + source + "\nROLLBACK;",
            text=True,
            check=True,
            timeout=90,
        )
    finally:
        subprocess.run(
            ["docker", "exec", args.container, "dropdb", "-U", "postgres", database],
            check=True,
            timeout=30,
        )
    print("PASS: BLS current Silver envelope (rollback-only, no canonical writes)")


if __name__ == "__main__":
    main()
