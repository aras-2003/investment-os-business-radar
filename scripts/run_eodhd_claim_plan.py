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
from scripts.run_eodhd_claim import DEPENDENCIES as CLAIM_DEPENDENCIES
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
    route = profiles["bounded_eodhd_approved_route_v1"]
    # New regression retains the current complete finalizer and execution guards.
    name = "p01_eodhd_plan_admission"
    setup_db(
        container,
        ledger,
        registered_bytes(ledger, "BR-C-EODHD-FINAL-01", finalizer),
        finalizer,
        route,
        claim,
        db=name,
        seed=b"SELECT 1;",
    )
    execute(
        container,
        name,
        [
            SETUP,
            bridge[BRIDGE],
            bundle[PLAN_DEPS],
            bundle[PLAN],
            bundle[PLAN_FIXTURE],
            bundle[PLAN_ROLLBACK],
            VERIFY,
        ],
    )
    # The immutable historical claim test deliberately inserts a cross-day slot.
    # Run it on its original exact dependency closure, not by disabling a guard
    # in the current schema. The original fixture remains byte-identical.
    name = "p01_eodhd_plan_old_regression"
    chunks = [verified(route["dependency_fixture"], route["dependency_fixture_sha256"])]
    for key, path, digest in CLAIM_DEPENDENCIES:
        chunks.append(registered_bytes(ledger, key, {"source": path, "sha256": digest}))
    chunks.extend(
        [
            verified(claim["dependency_fixture"], claim["dependency_fixture_sha256"]),
            registered_bytes(ledger, "BR-C-EODHD-CLAIM-01", claim),
            SETUP,
            bridge[BRIDGE],
            b"DELETE FROM vault.decrypted_secrets WHERE name<>'br_control_eodhd_route_iuit_v1';",
            bundle[PLAN_DEPS],
            bundle[PLAN],
            verified(claim["test"], claim["test_sha256"]),
            bundle[PLAN_ROLLBACK],
            VERIFY,
        ]
    )
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", name], check=True)
    execute(container, name, chunks)
    print("PASS: EODHD plan eight routes, old claim regression and exact predecessor rollback")


def execute(container, name, chunks):
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", name, "--single-transaction"]
    subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
