"""Run exact plan successor and rollback on fresh disposable databases."""

import subprocess

from scripts.check_eodhd_bridge import (
    BRIDGE,
    PLAN,
    PLAN_DEPS,
    PLAN_FIXTURE,
    PLAN_ROLLBACK,
    read_bundle,
    read_plan_bundle,
)
from scripts.run_eodhd_claim import verified

SETUP = b"""
CREATE SCHEMA br_worker_private;
REVOKE ALL ON SCHEMA br_worker_private FROM PUBLIC, anon, authenticated, service_role;
GRANT USAGE ON SCHEMA br_worker_private TO service_role;
CREATE TEMP TABLE p01_claim_predecessor AS
SELECT pg_get_functiondef(oid) AS ddl,proacl,proowner,proconfig
FROM pg_proc
WHERE oid='investment_os_internal.br_eodhd_claim_and_reserve_v1(uuid,text)'::regprocedure;
"""
VERIFY = b"""
DO $verify$
BEGIN
    IF NOT EXISTS(
        SELECT 1 FROM p01_claim_predecessor a JOIN pg_proc p
        ON p.oid='investment_os_internal.br_eodhd_claim_and_reserve_v1(uuid,text)'::regprocedure
        WHERE a.ddl=pg_get_functiondef(p.oid) AND a.proacl IS NOT DISTINCT FROM p.proacl
            AND a.proowner=p.proowner AND a.proconfig IS NOT DISTINCT FROM p.proconfig
    ) THEN RAISE EXCEPTION 'EODHD_PLAN_PREDECESSOR_ROLLBACK'; END IF;
END;
$verify$;
"""


def run_plan(container, ledger, profiles, setup_db, registered_bytes):
    tracked = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    bundle = read_plan_bundle(tracked)
    if not bundle:
        return
    bridge = read_bundle(tracked)
    finalizer = profiles["bounded_eodhd_finalizer_v1"]
    claim = profiles["bounded_eodhd_claim_reserve_v1"]
    for name, test in (
        ("p01_eodhd_plan_admission", bundle[PLAN_FIXTURE]),
        ("p01_eodhd_plan_old_regression", verified(claim["test"], claim["test_sha256"])),
    ):
        setup_db(
            container,
            ledger,
            registered_bytes(ledger, "BR-C-EODHD-FINAL-01", finalizer),
            finalizer,
            profiles["bounded_eodhd_approved_route_v1"],
            claim,
            db=name,
            seed=b"SELECT 1;",
        )
        cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
        cmd += ["-U", "postgres", "-d", name, "--single-transaction"]
        chunks = [
            SETUP,
            bridge[BRIDGE],
            bundle[PLAN_DEPS],
            bundle[PLAN],
            test,
            bundle[PLAN_ROLLBACK],
            VERIFY,
        ]
        subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
    print("PASS: EODHD plan eight routes, old claim regression and exact predecessor rollback")
