"""Offline PostgreSQL regression for historical Gold research metrics."""

import argparse
import json
import subprocess
from pathlib import Path

from scripts.bls_gold_release import DDL, EXPECTED, SILVER_FP, SUMMARY, VIEW, render
from scripts.bls_history_candidate import make_candidate
from scripts.shared_bronze_release import CATALOG
from tests.test_bls_history_candidate import captures


def run(container):
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", "postgres"]

    def sql(body):
        return subprocess.run(
            cmd, input=body, text=True, capture_output=True, check=True, timeout=60
        ).stdout.strip()

    catalog = sql("SET search_path=pg_catalog,pg_temp;\n" + CATALOG + ";")
    silver = sql("SET search_path=pg_catalog,pg_temp;\n" + SILVER_FP + ";")
    forward = render(Path(DDL).read_text(), make_candidate(captures()), catalog, silver)
    sql(forward)
    sql(Path("tests/fixtures/bls_gold_research_parity.sql").read_text())
    if json.loads(sql(SUMMARY)) != EXPECTED:
        raise ValueError("Gold summary")
    failure = subprocess.run(
        cmd, input=forward, text=True, capture_output=True, check=False, timeout=60
    )
    if failure.returncode == 0 or "BLS_GOLD_TARGET_DRIFT" not in failure.stderr:
        raise ValueError("Gold create-only guard")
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
    print("PASS: Gold 1292 calendar keys, 1250 values, explicit gaps, exact lineage and ACL")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    run(parser.parse_args().container)
