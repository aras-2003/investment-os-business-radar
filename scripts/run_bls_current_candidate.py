"""Offline BLS current Bronze and Silver qualification; never deploy or fetch."""

import argparse
import subprocess
from pathlib import Path

from scripts.treasury_tick_activation_candidate import bls_candidate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    args = parser.parse_args()
    cmd = ["docker", "exec", "-i", args.container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", "postgres"]
    paths = (
        "business-radar/bronze/shared/capture_schema_v5.sql",
        "business-radar/bronze/bls/parse_current_v1.sql",
        "business-radar/bronze/bls/capture_current_v1.sql",
        "tests/fixtures/bls_current_parser_parity.sql",
        "tests/fixtures/bls_current_capture_parity.sql",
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
            "business-radar/bronze/shared/capture_schema_v5.sql",
            "business-radar/bronze/bls/parse_current_v1.sql",
            "business-radar/bronze/bls/capture_current_v1.sql",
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
    paths = (
        "business-radar/control-plane/audit/execution_schema_v1.sql",
        "business-radar/control-plane/audit/execution_schema_v2.sql",
        "business-radar/control-plane/audit/execution_schema_v3.sql",
        "business-radar/bronze/bls/request_body_v1.sql",
        "scripts/templates/bls_current_silver_dependencies.sql.in",
        "tests/fixtures/control_dispatch_dependencies.sql",
        "scripts/templates/bls_single_transport_dependencies.sql.in",
        "business-radar/control-plane/orchestration/select_bls_scope_v1.sql",
        "business-radar/control-plane/orchestration/dispatch_bls_single_v1.sql",
        "business-radar/control-plane/orchestration/read_bls_single_v1.sql",
        "tests/fixtures/control_bls_single_parity.sql",
        "business-radar/bronze/shared/capture_schema_v1.sql",
        "business-radar/bronze/shared/capture_schema_v2.sql",
        "business-radar/bronze/shared/capture_schema_v3.sql",
        "business-radar/bronze/shared/capture_schema_v4.sql",
        "business-radar/bronze/shared/capture_schema_v5.sql",
        "business-radar/bronze/bls/parse_current_v1.sql",
        "business-radar/bronze/bls/capture_current_v1.sql",
        "business-radar/bronze/bls/capture_current_v2.sql",
        "business-radar/silver/bls/plan_current_v1.sql",
        "business-radar/control-plane/audit/bind_bls_single_receipt_v1.sql",
        "business-radar/control-plane/orchestration/publish_bls_single_v1.sql",
        "scripts/templates/bls_publication_dependencies.sql.in",
        "tests/fixtures/control_bls_publication_parity.sql",
        "business-radar/control-plane/audit/bind_bls_single_failure_v1.sql",
        "business-radar/control-plane/orchestration/finish_bls_single_v1.sql",
        "scripts/templates/bls_single_lifecycle_dependencies.sql.in",
        "business-radar/control-plane/orchestration/tick_v4.sql",
        "tests/fixtures/control_bls_lifecycle_parity.sql",
    )
    database = "bls_current_transport"
    subprocess.run(
        ["docker", "exec", args.container, "createdb", "-U", "postgres", database],
        check=True,
        timeout=30,
    )
    try:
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
        subprocess.run(
            [*cmd[:-1], database],
            input="BEGIN; SET LOCAL statement_timeout='60s';\n"
            + bls_candidate(source)
            + "\nROLLBACK;",
            text=True,
            check=True,
            timeout=90,
        )
        print("PASS: Treasury v3 successor preserves real BLS routing/lifecycle")
    finally:
        subprocess.run(
            ["docker", "exec", args.container, "dropdb", "-U", "postgres", database],
            check=True,
            timeout=30,
        )
    print("PASS: BLS current transport (mock POST, exact scope and bound response)")


if __name__ == "__main__":
    main()
