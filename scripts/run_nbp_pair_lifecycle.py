"""Combined NBP pair success lifecycle with synthetic queue and receipt dependencies."""

import argparse
import subprocess
from pathlib import Path

from scripts import run_control_direct_pair as control
from scripts.run_nbp_daily_publish import DDL
from scripts.run_shared_tick_route_guard import rehearse as rehearse_route_guard
from scripts.treasury_tick_activation_candidate import nbp_candidate

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "business-radar/bronze/shared/capture_schema_v5.sql",
    "business-radar/bronze/nbp/parse_daily_pair_v1.sql",
    "business-radar/bronze/nbp/capture_daily_pair_v1.sql",
    "tests/fixtures/nbp_daily_lifecycle_dependencies.sql.in",
    "business-radar/control-plane/audit/bind_nbp_pair_receipt_v1.sql",
    "business-radar/control-plane/audit/bind_nbp_pair_failure_v1.sql",
    "business-radar/control-plane/orchestration/finalize_nbp_pair_v1.sql",
    "business-radar/control-plane/orchestration/finish_nbp_pair_v1.sql",
    "business-radar/control-plane/audit/route_nbp_pair_receipts_v1.sql",
    "tests/fixtures/nbp_daily_receipt_route_parity.sql",
    "tests/fixtures/nbp_daily_lifecycle_parity.sql",
    "tests/fixtures/nbp_daily_failure_parity.sql",
    "business-radar/bronze/treasury/parse_snapshot_v1.sql",
    "business-radar/bronze/treasury/capture_snapshot_v1.sql",
    "business-radar/control-plane/orchestration/plan_next_action_v1.sql",
    "business-radar/control-plane/orchestration/dispatch_execution_v1.sql",
    "business-radar/control-plane/orchestration/finalize_execution_v2.sql",
    "business-radar/control-plane/orchestration/tick_v1.sql",
    "business-radar/control-plane/orchestration/tick_v2.sql",
    "tests/fixtures/control_tick_two_routes_parity.sql",
    "business-radar/control-plane/orchestration/tick_v3.sql",
    "tests/fixtures/control_tick_pending_transport_parity.sql",
)


def run(container):
    db = "nbp_daily_lifecycle_candidate"
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", db], check=True)
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db]
    files = (
        control.SCHEMA,
        control.CLAIM,
        control.CANDIDATE,
        control.QUEUE_MOCK,
        control.DISPATCH_MOCK,
        control.DISPATCH,
        control.DISPATCH_TEST,
        control.READ_PAIR,
    )
    sql = "BEGIN;\nCREATE SCHEMA investment_os_internal;\n"
    sql += "\n".join((ROOT / path).read_text(encoding="utf-8") for path in files)
    sql += (
        "\nCREATE TABLE public.market_observations"
        + DDL.split("CREATE TABLE public.market_observations", 1)[1]
    )
    for version in range(1, 5):
        sql += "\n" + (
            ROOT / f"business-radar/bronze/shared/capture_schema_v{version}.sql"
        ).read_text(encoding="utf-8")
    sql += "\n" + "\n".join((ROOT / path).read_text(encoding="utf-8") for path in FILES)
    subprocess.run(cmd, input=sql + "\nROLLBACK;\n", text=True, check=True, timeout=30)
    print("PASS: NBP pair lifecycle, six facts and receipts, late rollback and replay")
    subprocess.run(
        cmd, input=nbp_candidate(sql) + "\nROLLBACK;\n", text=True, check=True, timeout=30
    )
    print("PASS: Treasury v3 successor preserves real NBP routing/lifecycle")
    rehearse_route_guard(cmd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    run(parser.parse_args().container)
