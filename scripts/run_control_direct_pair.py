"""Run the shared direct pair schema candidate in an isolated database."""

import argparse
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "business-radar/control-plane/audit/execution_schema_v1.sql"
CLAIM = "business-radar/control-plane/orchestration/claim_execution_v1.sql"
CANDIDATE = "business-radar/control-plane/audit/execution_schema_v2.sql"
TEST = "tests/fixtures/control_direct_pair_candidate.sql"
QUEUE_MOCK = "tests/fixtures/control_dispatch_dependencies.sql"
DISPATCH_MOCK = "tests/fixtures/control_nbp_dispatch_mock.sql"
DISPATCH = "business-radar/control-plane/orchestration/dispatch_nbp_pair_v1.sql"
DISPATCH_TEST = "tests/fixtures/control_nbp_dispatch_test.sql"
READ_PAIR = "business-radar/control-plane/orchestration/read_nbp_pair_v1.sql"
READ_TEST = "tests/fixtures/control_nbp_read_pair_test.sql"


def run(container):
    db = "control_direct_pair_candidate"
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", db], check=True)
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db]
    # The disposable cluster has the managed-role doubles from the shared runner.
    sql = "BEGIN;\nCREATE SCHEMA investment_os_internal;\n"
    sql += "\n".join(
        (ROOT / path).read_text(encoding="utf-8")
        for path in (
            SCHEMA,
            CLAIM,
            CANDIDATE,
            TEST,
            QUEUE_MOCK,
            DISPATCH_MOCK,
            DISPATCH,
            DISPATCH_TEST,
            READ_PAIR,
            READ_TEST,
        )
    )
    subprocess.run(cmd, input=sql + "\nROLLBACK;\n", text=True, check=True, timeout=30)
    print(
        "PASS: shared direct pair reservation shape, cross-role uniqueness and legacy claim parity"
    )
    sql = "BEGIN;\nCREATE SCHEMA investment_os_internal;\n"
    sql += "\n".join(
        (ROOT / path).read_text(encoding="utf-8")
        for path in (
            SCHEMA,
            CANDIDATE,
            "business-radar/control-plane/audit/execution_schema_v3.sql",
            "tests/fixtures/control_execution_bls_scope_parity.sql",
        )
    )
    subprocess.run(cmd, input=sql + "\nROLLBACK;\n", text=True, check=True, timeout=30)
    print("PASS: BLS immutable three-occurrence single-response scope")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    run(parser.parse_args().container)
