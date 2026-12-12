"""Offline PostgreSQL regression of the exact Silver view and readback."""

import argparse
import json
import subprocess
from pathlib import Path

from scripts.bls_history_candidate import make_candidate
from scripts.bls_silver_release import DDL, READBACK, VIEW, render
from scripts.deploy_bls_silver import parity
from scripts.shared_bronze_release import CATALOG
from tests.test_bls_history_candidate import captures


def run(container):
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", "postgres"]

    def sql(body):
        return subprocess.run(
            cmd, input=body, text=True, capture_output=True, check=True, timeout=30
        ).stdout.strip()

    fingerprint = sql("SET search_path=pg_catalog;\n" + CATALOG + ";")
    forward = render(Path(DDL).read_text(), captures(), fingerprint)
    sql(forward)
    sql(Path("tests/fixtures/bls_silver_research_parity.sql").read_text())
    first = sql(READBACK)
    if not parity(json.loads(first), make_candidate(captures())):
        raise ValueError("Silver readback")
    failure = subprocess.run(
        cmd, input=forward, text=True, capture_output=True, check=False, timeout=30
    )
    if failure.returncode == 0 or "BLS_SILVER_TARGET_DRIFT" not in failure.stderr:
        raise ValueError("Existing view not rejected")
    if sql(READBACK) != first:
        raise ValueError("Failed replay changed view")
    for role in ("anon", "authenticated", "service_role"):
        failure = subprocess.run(
            cmd,
            input=f"SET ROLE {role}; SELECT count(*) FROM {VIEW};",
            text=True,
            capture_output=True,
            check=False,
            timeout=30,
        )
        if failure.returncode == 0:
            raise ValueError("Unexpected client access")
    print("PASS: BLS Silver 968 facts, exact lineage, ACL and create-only replay guard")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    run(parser.parse_args().container)
