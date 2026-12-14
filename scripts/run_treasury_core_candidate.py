"""Rehearse the complete disabled core on a fresh isolated PostgreSQL target."""

import subprocess
import time

from scripts.release_evidence import read_commit_file
from scripts.run_treasury_finalizer_v3_candidate import rehearse as rehearse_finalizer_v3
from scripts.run_treasury_gold_candidate import rehearse as rehearse_gold
from scripts.run_treasury_gold_release_candidate import rehearse as rehearse_gold_release
from scripts.run_treasury_h15_candidate import rehearse as rehearse_h15
from scripts.run_treasury_silver_candidate import rehearse as rehearse_silver
from scripts.run_treasury_smoke_candidate import rehearse as rehearse_smoke
from scripts.run_treasury_warsaw_activation import rehearse as rehearse_activation
from scripts.run_treasury_warsaw_candidate import rehearse as rehearse_warsaw
from scripts.shared_bronze_release import PATHS
from scripts.shared_scheduler_release import CORE_CATALOG, LEGACY_CATALOG
from scripts.treasury_bridge_release import make_forward as bridge_forward
from scripts.treasury_bridge_release import make_readback as bridge_readback
from scripts.treasury_core_candidate import BRONZE_CATALOG, make_forward
from scripts.treasury_route_release import make_forward as route_forward
from scripts.treasury_route_release import make_readback as route_readback

NAME = "radar-ci-treasury-core"
IMAGE = "postgres:17.12-bookworm"


def run():
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    cmd = ["docker", "exec", "-i", NAME, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", "postgres"]

    def sql(body, expected=None, *, fingerprint=None, failure=None, extra=()):
        args = cmd.copy() + list(extra)
        if fingerprint is not None:
            args += ["-v", f"expected_bronze={fingerprint}"]
        result = subprocess.run(
            args, input=body, text=True, capture_output=True, check=False, timeout=30
        )
        if failure is not None:
            if result.returncode == 0 or failure not in result.stderr:
                raise ValueError("Treasury core expected rejection missing")
        elif result.returncode:
            raise ValueError("Treasury core isolated SQL failed: " + result.stderr[-2000:])
        if expected is not None and result.stdout.strip() != expected:
            raise ValueError("Treasury core readback mismatch")
        return result.stdout.strip()

    subprocess.run(
        [
            "docker",
            "run",
            "--detach",
            "--rm",
            "--name",
            NAME,
            "--network",
            "none",
            "--env",
            "POSTGRES_HOST_AUTH_METHOD=trust",
            IMAGE,
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    try:
        for _ in range(60):
            ready = subprocess.run(
                ["docker", "exec", NAME, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"],
                capture_output=True,
                timeout=5,
            )
            if ready.returncode == 0:
                break
            time.sleep(1)
        else:
            raise ValueError("Treasury isolated PostgreSQL not ready")
        sql(
            "CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN;"
            "CREATE ROLE service_role NOLOGIN; CREATE SCHEMA investment_os_internal;"
        )
        for path in PATHS:
            sql(read_commit_file(commit, path).decode())
        for path in (
            "tests/fixtures/control_dispatch_dependencies.sql",
            "tests/fixtures/control_finalize_dependencies.sql",
        ):
            sql(read_commit_file(commit, path).decode())
        sql("CREATE TABLE vault.secrets(name text NOT NULL);")
        catalog = "SET search_path=pg_catalog;\n" + BRONZE_CATALOG + ";"
        expected = sql(catalog)
        forward = make_forward(commit)
        absent = (
            "SELECT to_regclass('investment_os_internal.br_control_execution_v1') IS NULL"
            " AND to_regprocedure('investment_os_internal.br_control_tick_v1()') IS NULL;"
        )
        sql(forward, fingerprint="0" * 64, failure="TREASURY_CORE_TARGET_DRIFT")
        sql(absent, "t")
        # Full DDL and in-transaction postconditions; roll back rather than commit.
        sql(forward.removesuffix("COMMIT;\n") + "ROLLBACK;\n", fingerprint=expected)
        sql(absent, "t")
        sql(catalog, expected)
        sql(forward, fingerprint=expected)
        sql(absent, "f")
        sql(catalog, expected)
        sql(
            "SELECT investment_os_internal.br_control_tick_v1()->>'status';",
            "BLOCKED_CONFIGURATION",
        )
        sql(forward, fingerprint=expected, failure="TREASURY_CORE_TARGET_DRIFT")
        sql("SELECT count(*) FROM investment_os_internal.br_control_execution_v1;", "0")
        sql("SELECT count(*) FROM net.mock_queue;", "0")
        print("PASS: Treasury exact disabled core, rollback, catalog parity and replay denial")
        # Signature-compatible inactive scheduler fixture, no real cron/network.
        sql(
            "CREATE SCHEMA cron; CREATE TABLE cron.job("
            "jobid bigint, jobname text, schedule text, command text, "
            "username text, database text, active boolean);"
            "INSERT INTO cron.job VALUES (1,'business-radar-control-plane','*/5 * * * *',"
            "'SELECT investment_os_internal.br_control_tick_v1();','postgres','postgres',false);"
            "GRANT USAGE ON SCHEMA investment_os_internal TO service_role;"
        )
        core = sql("SET search_path=pg_catalog;\n" + CORE_CATALOG + ";")
        legacy = sql("SET search_path=pg_catalog;\n" + LEGACY_CATALOG + ";")
        extra = ("-v", f"expected_core={core}", "-v", f"expected_legacy={legacy}")
        bridge = bridge_forward(commit)
        absent_bridge = (
            "SELECT to_regnamespace('br_worker_private') IS NULL "
            "AND to_regprocedure('public.br_worker_claim_treasury_v1(uuid,text)') IS NULL;"
        )
        sql(bridge, fingerprint="0" * 64, extra=extra, failure="TREASURY_BRIDGE_BASELINE")
        sql(bridge.removesuffix("COMMIT;\n") + "ROLLBACK;\n", fingerprint=expected, extra=extra)
        sql(absent_bridge, "t")
        sql(bridge, fingerprint=expected, extra=extra)
        sql(absent_bridge, "f")
        sql(bridge_readback(), fingerprint=expected, extra=extra)
        sql(bridge, fingerprint=expected, extra=extra, failure="TREASURY_BRIDGE_EXISTS_OR_LOCKED")
        sql("SELECT has_schema_privilege('service_role','investment_os_internal','USAGE');", "t")
        sql("SELECT count(*) FROM investment_os_internal.br_control_execution_v1;", "0")
        sql("SELECT count(*) FROM net.mock_queue;", "0")
        print("PASS: exact bridge release, rollback, disabled claim, ACL and replay rejection")
        # Synthetic Vault only; no actual credentials or network.
        sql("""
            CREATE FUNCTION vault.create_secret(text,text,text,uuid DEFAULT NULL)
            RETURNS uuid LANGUAGE plpgsql AS $mock$
            BEGIN
                INSERT INTO vault.secrets VALUES ($2);
                INSERT INTO vault.decrypted_secrets VALUES ($2,$1);
                RETURN gen_random_uuid();
            END;
            $mock$;
            INSERT INTO vault.secrets VALUES ('br_dol_edge_gateway_jwt_v1');
            INSERT INTO vault.decrypted_secrets VALUES (
                'br_dol_edge_gateway_jwt_v1',
                'e30.' || translate(replace(encode(convert_to(
                    jsonb_build_object('role','anon','ref',repeat('x',20),'exp',4102444800)::text,
                    'UTF8'),'base64'),chr(10),''),'+/=','-_') || '.synthetic'
            );
        """)
        route = route_forward(commit)
        route_extra = (*extra, "-v", "project_ref=" + "x" * 20)
        absent_route = (
            "SELECT count(*) FROM vault.secrets WHERE name='br_control_treasury_route_v1';"
        )
        sql(
            route,
            fingerprint=expected,
            extra=(*extra, "-v", "project_ref=" + "y" * 20),
            failure="TREASURY_ROUTE_INSTALL_REJECTED",
        )
        sql(absent_route, "0")
        sql(
            route.removesuffix("COMMIT;\n") + "ROLLBACK;\n",
            fingerprint=expected,
            extra=route_extra,
        )
        sql(absent_route, "0")
        sql(route, fingerprint=expected, extra=route_extra)
        sql(absent_route, "1")
        sql(route_readback(), fingerprint=expected, extra=route_extra)
        sql(
            route,
            fingerprint=expected,
            extra=route_extra,
            failure="TREASURY_ROUTE_EXISTS_OR_TARGET",
        )
        sql(
            "SELECT investment_os_internal.br_control_dispatch_execution_v1("
            "'B.TREASURY.CAPTURE.001')->>'status';",
            "BLOCKED_AUTHORIZATION",
        )
        sql("SELECT count(*) FROM investment_os_internal.br_control_execution_v1;", "0")
        sql("SELECT count(*) FROM net.mock_queue;", "0")
        print("PASS: disabled Treasury route, target-bound anon, rollback and replay rejection")
        rehearse_smoke(sql, commit, expected, route_extra)
        rehearse_warsaw(sql, commit)
        rehearse_activation(sql, commit, expected, route_extra)
        rehearse_silver(sql, commit)
        rehearse_h15(sql, commit)
        rehearse_gold(sql, commit)
        rehearse_gold_release(sql, commit)
        rehearse_finalizer_v3(sql, commit)
    finally:
        subprocess.run(["docker", "rm", "-f", NAME], capture_output=True, timeout=15)


if __name__ == "__main__":
    run()
