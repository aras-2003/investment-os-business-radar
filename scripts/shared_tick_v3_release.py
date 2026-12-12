"""Exact forward-only correction of the disabled shared tick; no activation."""

import re
from datetime import datetime

from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "SHARED_TICK_V3"
SCOPE = "SHARED_TICK_V3_DISABLED_PRODUCTION_RELEASE_V1"
PATH = "business-radar/control-plane/orchestration/tick_v3.sql"
PINNED = "245010176e8483d66989b1f52a30c941341761821205315bbb03cc3728e8bd59"
BASELINE = "8ac93acc69d7021fe683fbb24aac8d964217211bd2e6ee4618af039f36a79e33"
TARGET = "f443d8917e4f5aed920ff6dea848d4c7ffda9322cd530d650bee678fec708be0"
TICK = "investment_os_internal.br_control_tick_v1()"
REVIEWS = {"exact_main_artifact", "hosted_test_rollback", "disabled_production_baseline"}

SETUP = """BEGIN;
SET LOCAL search_path=pg_catalog;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='60s';
"""
GUARD = f"""DO $guard$
BEGIN
    IF current_user<>'postgres' OR current_database()<>'postgres'
       OR NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended('B.TREASURY.CAPTURE.001',0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended('B.NBP.CAPTURE.001',0))
       OR (SELECT count(*) FROM cron.job WHERE jobname='business-radar-control-plane'
           OR command LIKE '%br_control_tick_v1%')<>1
       OR NOT EXISTS (SELECT 1 FROM cron.job WHERE jobname='business-radar-control-plane'
           AND NOT active AND schedule='*/5 * * * *'
           AND command='SELECT {TICK};' AND username='postgres' AND database='postgres')
       OR EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
           WHERE state='REQUESTED')
       OR EXISTS (SELECT 1 FROM vault.secrets WHERE name IN
           ('br_control_treasury_route_v1','br_control_nbp_daily_route_v1'))
       OR NOT EXISTS (SELECT 1 FROM pg_proc WHERE oid=to_regprocedure('{TICK}')
           AND NOT prosecdef AND proowner='postgres'::regrole
           AND proconfig=ARRAY['search_path=""'])
       OR EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN
           ('anon','authenticated','service_role')
           AND has_function_privilege(oid,'{TICK}','EXECUTE'))
    THEN RAISE EXCEPTION 'SHARED_TICK_NOT_DISABLED_OR_ACL_DRIFT'; END IF;
END
$guard$;
"""
IDENTITY = f"encode(sha256(convert_to(pg_get_functiondef('{TICK}'::regprocedure),'UTF8')),'hex')"


def assert_identity(expected):
    return f"""DO $identity$
BEGIN
    IF {IDENTITY} IS DISTINCT FROM '{expected}'
    THEN RAISE EXCEPTION 'SHARED_TICK_IDENTITY'; END IF;
END
$identity$;
"""


def make_forward(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid shared tick commit")
    raw = read(commit, PATH)
    if digest(raw) != PINNED:
        raise ValueError("Shared tick source drift")
    return (
        SETUP
        + GUARD
        + assert_identity(BASELINE)
        + raw.decode()
        + GUARD
        + assert_identity(TARGET)
        + "COMMIT;\n"
    )


def make_readback():
    return (
        SETUP.replace("BEGIN;", "BEGIN READ ONLY;", 1)
        + assert_identity(TARGET)
        + GUARD
        + "ROLLBACK;\n"
    )


def candidate_digest(commit):
    return digest(make_forward(commit).encode())


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or not SHA.fullmatch(commit)
        or evidence["commit"] != commit
        or evidence["candidate_sha256"] != candidate
        or not re.fullmatch(r"[0-9a-f]{64}", candidate)
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["baseline_tick_sha256"] != BASELINE
        or evidence["test_target_tick_sha256"] != TARGET
        or evidence["activation_allowed"] is not False
    ):
        raise ValueError("Shared tick release identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Shared tick evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Shared tick private review references")
