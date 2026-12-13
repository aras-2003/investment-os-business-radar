"""Exact protected activation of the existing Treasury route and two pinned functions."""

import re
from datetime import datetime
from uuid import UUID

from scripts.release_evidence import SHA, digest, read_commit_file, verify_main
from scripts.run_treasury_warsaw_candidate import ARTIFACTS
from scripts.shared_scheduler_release import CORE_CATALOG
from scripts.treasury_route_release import POST
from scripts.treasury_smoke_candidate import (
    ACTIVE_SCHEDULER,
    AFTER_BASE,
    BRIDGE_POST,
    LOCK,
    NBP_GUARD,
    PREFIX,
    SETUP,
    TARGET,
)

PACKAGE = "TREASURY_WARSAW_ACTIVATION"
SCOPE = "TREASURY_WARSAW_ACTIVATION_PRODUCTION_RELEASE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
REVIEWS = {
    "exact_main_artifact",
    "hosted_test_rollback",
    "verified_production_smoke",
    "shared_scheduler_and_source_scope",
    "production_boundary",
}
HASH_KEYS = (
    "bronze_catalog_sha256",
    "core_catalog_sha256",
    "unchanged_core_sha256",
    "legacy_catalog_sha256",
    "helper_sha256",
    "smoke_capture_sha256",
)
SETTINGS = {
    "expected_bronze": HASH_KEYS[0],
    "expected_core": HASH_KEYS[1],
    "expected_unchanged_core": HASH_KEYS[2],
    "expected_legacy": HASH_KEYS[3],
    "expected_helper": HASH_KEYS[4],
    "expected_smoke_capture": HASH_KEYS[5],
    "smoke_execution_id": "smoke_execution_id",
    "project_ref": "project_ref",
}
DISPATCH = "investment_os_internal.br_control_dispatch_execution_v1(text)"
PLANNER = "investment_os_internal.br_control_plan_treasury_slot_v1(timestamptz)"
HELPER = "public.decision_radar_warsaw_slot_v1(timestamptz,text)"
OTHER_CORE = CORE_CATALOG + f" WHERE s<>'{DISPATCH}'"
HELPER_HASH = f"""SELECT encode(sha256(convert_to(
    pg_get_functiondef(to_regprocedure('{HELPER}')),'UTF8')),'hex')"""
EXTRA = """SELECT set_config('br.release.expected_unchanged_core', :'expected_unchanged_core', true);
SELECT set_config('br.release.expected_helper', :'expected_helper', true);
SELECT set_config('br.release.expected_smoke_capture', :'expected_smoke_capture', true);
SELECT set_config('br.release.smoke_execution_id', :'smoke_execution_id', true);
"""
COMMON = f"""DO $identity$
BEGIN
    IF ({OTHER_CORE}) IS DISTINCT FROM current_setting('br.release.expected_unchanged_core')
       OR ({HELPER_HASH}) IS DISTINCT FROM current_setting('br.release.expected_helper')
       OR NOT EXISTS (SELECT 1 FROM pg_proc WHERE oid=to_regprocedure('{HELPER}')
           AND provolatile='i' AND NOT prosecdef)
       OR NOT EXISTS (
           SELECT 1 FROM investment_os_internal.br_control_execution_v1 e
           JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=e.result_ref
           WHERE e.execution_id=current_setting('br.release.smoke_execution_id')::uuid
             AND e.process_id='B.TREASURY.CAPTURE.001' AND e.transport_kind='EDGE_CLAIM'
             AND e.state='SUCCEEDED' AND e.claimed_at IS NOT NULL AND e.reason IS NULL
             AND c.source_profile='US_TREASURY_STATIC'
             AND c.body_sha256=current_setting('br.release.expected_smoke_capture')
             AND c.body_sha256=encode(sha256(c.body),'hex'))
    THEN RAISE EXCEPTION 'TREASURY_WARSAW_IDENTITY'; END IF;
END;
$identity$;
"""
BEFORE = f"""DO $before$
BEGIN
    IF to_regprocedure('{PLANNER}') IS NOT NULL
       OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
           WHERE process_id='B.TREASURY.CAPTURE.001')<>1
       OR EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
           WHERE state='REQUESTED')
    THEN RAISE EXCEPTION 'TREASURY_WARSAW_BASELINE'; END IF;
END;
$before$;
"""
UPDATE = """DO $activate$
DECLARE
    route_id uuid;
    cfg jsonb;
BEGIN
    SELECT id,decrypted_secret::jsonb INTO STRICT route_id,cfg
    FROM vault.decrypted_secrets WHERE name='br_control_treasury_route_v1';
    PERFORM vault.update_secret(route_id,(cfg-'due_hour_utc'
        ||jsonb_build_object('enabled',true,'cadence','WARSAW_08_20'))::text);
EXCEPTION WHEN OTHERS THEN
    RAISE EXCEPTION 'TREASURY_WARSAW_ROUTE_UPDATE';
END;
$activate$;
"""
POST_ROUTE = POST.replace(
    "IF observed IS DISTINCT FROM cfg",
    "IF observed IS DISTINCT FROM (cfg-'due_hour_utc'"
    "||jsonb_build_object('enabled',true,'cadence','WARSAW_08_20'))",
)
# The pre-install core fingerprint includes the replaced dispatcher. Keep all other checks.
CORE_LINE = (
    f"       OR ({CORE_CATALOG}) IS DISTINCT FROM current_setting('br.release.expected_core')\n"
)
if AFTER_BASE.count(CORE_LINE) != 1 or POST_ROUTE == POST:
    raise ValueError("Treasury activation prerequisite changed")
AFTER = AFTER_BASE.replace(CORE_LINE, "")
POST_PREFIX = ACTIVE_SCHEDULER + BRIDGE_POST + NBP_GUARD + POST_ROUTE


def sources(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid Treasury Warsaw commit")
    result = []
    for path, expected in ARTIFACTS[1:]:
        raw = read(commit, path)
        if digest(raw) != expected:
            raise ValueError("Treasury Warsaw source drift")
        result.append(raw.decode())
    return result


def function_guard(sql, signature, volatility):
    body = sql.split("AS $function$", 1)[1].split("$function$;", 1)[0]
    if "$body$" in body:
        raise ValueError("Unexpected Treasury function delimiter")
    return f"""DO $function_check$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_proc WHERE oid=to_regprocedure('{signature}')
        AND prosrc=$body${body}$body$ AND proowner='postgres'::regrole
        AND provolatile='{volatility}' AND NOT prosecdef
        AND proconfig=ARRAY['search_path=""'])
       OR EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
           WHERE has_function_privilege(r,'{signature}','EXECUTE'))
    THEN RAISE EXCEPTION 'TREASURY_WARSAW_FUNCTION'; END IF;
END;
$function_check$;
"""


def post(commit, read=read_commit_file):
    plan, dispatch = sources(commit, read)
    return (
        AFTER
        + POST_PREFIX
        + COMMON
        + function_guard(plan, PLANNER, "s")
        + function_guard(dispatch, DISPATCH, "v")
    )


def make_forward(commit, read=read_commit_file):
    plan, dispatch = sources(commit, read)
    return (
        "BEGIN;\n"
        + SETUP
        + TARGET
        + EXTRA
        + LOCK
        + PREFIX
        + AFTER_BASE
        + COMMON
        + BEFORE
        + plan
        + dispatch
        + UPDATE
        + post(commit, read)
        + "COMMIT;\n"
    )


def make_readback(commit, read=read_commit_file):
    return "BEGIN READ ONLY;\n" + SETUP + TARGET + EXTRA + post(commit, read) + "ROLLBACK;\n"


def candidate_digest(commit):
    return digest((make_forward(commit) + make_readback(commit)).encode())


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
        or evidence["cadence"] != "WARSAW_08_20"
        or any(not HEX.fullmatch(evidence[k]) for k in HASH_KEYS)
        or str(UUID(evidence["smoke_execution_id"])) != evidence["smoke_execution_id"]
    ):
        raise ValueError("Treasury Warsaw evidence identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Treasury Warsaw evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Treasury Warsaw private review references")
