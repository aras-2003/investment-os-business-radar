"""Guarded, non-activating registration of the single shared scheduler."""

import re
from datetime import datetime

from scripts.release_evidence import SHA, digest, verify_main
from scripts.shared_scheduler_candidate import CADENCE, COMMAND, JOB, REGISTER_DISABLED
from scripts.treasury_core_candidate import BRONZE_CATALOG, SIGNATURES, VERIFY

PACKAGE = "SHARED_SCHEDULER"
SCOPE = "SHARED_SCHEDULER_DISABLED_PRODUCTION_RELEASE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
REVIEWS = {
    "exact_main_artifact",
    "hosted_test_registration",
    "core_catalog_parity",
    "legacy_jobs_and_exclusive_administration",
    "inactive_only",
}

CORE_CATALOG = f"""SELECT encode(sha256(convert_to(
    coalesce(jsonb_agg(jsonb_build_array(s,pg_get_functiondef(to_regprocedure(s)),
      p.proowner::regrole::text,p.proacl::text) ORDER BY s)::text,'[]'),'UTF8')),'hex')
    FROM unnest(ARRAY[{SIGNATURES}]) s
    LEFT JOIN pg_proc p ON p.oid=to_regprocedure(s)"""
LEGACY_CATALOG = f"""SELECT encode(sha256(convert_to(
    coalesce(jsonb_agg(to_jsonb(j) ORDER BY jobid)::text,'[]'),'UTF8')),'hex')
    FROM cron.job j WHERE jobname IS DISTINCT FROM '{JOB}'"""
SETUP = """SET LOCAL search_path=pg_catalog;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='60s';
SELECT set_config('br.release.expected_bronze', :'expected_bronze', true);
SELECT set_config('br.release.expected_core', :'expected_core', true);
SELECT set_config('br.release.expected_legacy', :'expected_legacy', true);
"""
BASE = f"""DO $base$
BEGIN
    IF current_user <> 'postgres' OR current_database() <> 'postgres'
       OR NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname='pg_cron'
           AND extversion='1.6.4')
       OR EXISTS (SELECT 1 FROM vault.secrets WHERE name='br_control_treasury_route_v1')
       OR to_regnamespace('br_worker_private') IS NOT NULL
       OR to_regprocedure('public.br_worker_claim_treasury_v1(uuid,text)') IS NOT NULL
       OR EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1)
    THEN RAISE EXCEPTION 'SCHEDULER_CORE_NOT_DISABLED'; END IF;
    IF ({CORE_CATALOG}) IS DISTINCT FROM current_setting('br.release.expected_core')
       OR ({BRONZE_CATALOG}) IS DISTINCT FROM current_setting('br.release.expected_bronze')
       OR ({LEGACY_CATALOG}) IS DISTINCT FROM current_setting('br.release.expected_legacy')
    THEN RAISE EXCEPTION 'SCHEDULER_CATALOG_DRIFT'; END IF;
END;
$base$;
"""
POST = f"""DO $post$
BEGIN
    IF (SELECT count(*) FROM cron.job WHERE jobname='{JOB}'
        OR command LIKE '%br_control_tick_v1%') <> 1
       OR NOT EXISTS (SELECT 1 FROM cron.job WHERE jobname='{JOB}'
          AND schedule='{CADENCE}' AND command='{COMMAND}'
          AND username='postgres' AND database='postgres' AND NOT active)
    THEN RAISE EXCEPTION 'SCHEDULER_BINDING_MISMATCH'; END IF;
END;
$post$;
"""


def make_forward():
    return "BEGIN;\n" + SETUP + BASE + VERIFY + REGISTER_DISABLED + BASE + POST + "COMMIT;\n"


def make_readback():
    return "BEGIN READ ONLY;\n" + SETUP + BASE + VERIFY + POST + "ROLLBACK;\n"


def candidate_digest(commit):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid scheduler candidate commit")
    return digest(make_forward().encode())


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or not SHA.fullmatch(commit)
        or evidence["commit"] != commit
        or not HEX.fullmatch(candidate)
        or evidence["candidate_sha256"] != candidate
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or any(
            not HEX.fullmatch(evidence[k])
            for k in ("test_catalog_sha256", "core_catalog_sha256", "legacy_catalog_sha256")
        )
    ):
        raise ValueError("Scheduler release identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Scheduler evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Scheduler private review references")
