"""Guarded installation of the pinned Treasury claim bridge, without activation."""

import re
from datetime import datetime

from scripts.release_evidence import SHA, digest, read_commit_file, verify_main
from scripts.shared_scheduler_release import CORE_CATALOG, LEGACY_CATALOG
from scripts.shared_scheduler_release import POST as SCHEDULER_POST
from scripts.treasury_core_candidate import BRONZE_CATALOG, RELATION, SIGNATURES

PACKAGE = "TREASURY_BRIDGE"
SCOPE = "TREASURY_DISABLED_CLAIM_BRIDGE_PRODUCTION_RELEASE_V1"
PATH = "infrastructure/security/treasury_claim_bridge_v1.sql"
PINNED = "aaabdcdb2714e4fd1bbbf57c21ad39227d8fd89b88f19c038f57092fcc678dbb"
HEX = re.compile(r"[0-9a-f]{64}")
REVIEWS = {
    "exact_main_artifact",
    "hosted_test_bridge",
    "production_boundary",
    "effective_api_exposure",
    "inactive_only",
}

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
       OR EXISTS (SELECT 1 FROM vault.secrets WHERE name='br_control_treasury_route_v1')
       OR EXISTS (SELECT 1 FROM {RELATION})
       OR NOT (SELECT relrowsecurity FROM pg_class WHERE oid='{RELATION}'::regclass)
       OR EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
           CROSS JOIN unnest(ARRAY['{RELATION}','investment_os_internal.br_bronze_capture_v1']) t
           WHERE has_any_column_privilege(r,t,'SELECT,INSERT,UPDATE,REFERENCES')
              OR has_table_privilege(r,t,'DELETE,TRUNCATE,TRIGGER'))
       OR EXISTS (SELECT 1 FROM unnest(ARRAY[{SIGNATURES}]) s
           CROSS JOIN unnest(ARRAY['anon','authenticated','service_role']) r
           WHERE to_regprocedure(s) IS NULL
              OR has_function_privilege(r,to_regprocedure(s),'EXECUTE'))
       OR (SELECT count(*) FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')) <> 3
       OR EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
           AND (rolcanlogin OR rolsuper OR rolcreaterole))
       OR ({CORE_CATALOG}) IS DISTINCT FROM current_setting('br.release.expected_core')
       OR ({BRONZE_CATALOG}) IS DISTINCT FROM current_setting('br.release.expected_bronze')
       OR ({LEGACY_CATALOG}) IS DISTINCT FROM current_setting('br.release.expected_legacy')
    THEN RAISE EXCEPTION 'TREASURY_BRIDGE_BASELINE'; END IF;
END;
$base$;
"""
ABSENT = """DO $absent$
BEGIN
    IF to_regnamespace('br_worker_private') IS NOT NULL
       OR to_regprocedure('public.br_worker_claim_treasury_v1(uuid,text)') IS NOT NULL
       OR NOT pg_try_advisory_xact_lock(hashtextextended('br.treasury.bridge.release',0))
    THEN RAISE EXCEPTION 'TREASURY_BRIDGE_EXISTS_OR_LOCKED'; END IF;
END;
$absent$;
"""
POST = """DO $post$
DECLARE
    private_fn regprocedure := 'br_worker_private.claim_treasury_v1(uuid,text)'::regprocedure;
    public_fn regprocedure := 'public.br_worker_claim_treasury_v1(uuid,text)'::regprocedure;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_namespace
           WHERE nspname='br_worker_private' AND nspowner=current_user::regrole)
       OR (SELECT count(*) FROM pg_proc WHERE pronamespace='br_worker_private'::regnamespace) <> 1
       OR NOT EXISTS (SELECT 1 FROM pg_proc WHERE oid=private_fn AND prosecdef
           AND proowner=current_user::regrole AND proconfig=ARRAY['search_path=""'])
       OR NOT EXISTS (SELECT 1 FROM pg_proc WHERE oid=public_fn AND NOT prosecdef
           AND proowner=current_user::regrole AND proconfig=ARRAY['search_path=""'])
       OR NOT has_schema_privilege('service_role','br_worker_private','USAGE')
       OR has_schema_privilege('service_role','br_worker_private','CREATE')
       OR NOT has_function_privilege('service_role',private_fn,'EXECUTE')
       OR NOT has_function_privilege('service_role',public_fn,'EXECUTE')
       OR EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated']) r
           WHERE has_schema_privilege(r,'br_worker_private','USAGE,CREATE')
              OR has_function_privilege(r,private_fn,'EXECUTE')
              OR has_function_privilege(r,public_fn,'EXECUTE'))
       OR EXISTS (SELECT 1 FROM pg_proc p CROSS JOIN LATERAL aclexplode(p.proacl) a
           WHERE p.oid IN (private_fn,public_fn)
             AND (a.grantee NOT IN (p.proowner,'service_role'::regrole)
                  OR (a.grantee='service_role'::regrole AND a.is_grantable)))
       OR EXISTS (SELECT 1 FROM pg_namespace n CROSS JOIN LATERAL aclexplode(n.nspacl) a
           WHERE n.nspname='br_worker_private'
             AND (a.grantee NOT IN (n.nspowner,'service_role'::regrole)
                  OR (a.grantee='service_role'::regrole AND a.is_grantable)))
    THEN RAISE EXCEPTION 'TREASURY_BRIDGE_ACL'; END IF;
END;
$post$;
"""
DENIAL = """SET LOCAL ROLE service_role;
SELECT set_config('request.jwt.claims','{"role":"service_role"}',true);
DO $denied$
BEGIN
    IF public.br_worker_claim_treasury_v1(
         '00000000-0000-4000-8000-000000000001',repeat('0',64)) IS DISTINCT FROM false
    THEN RAISE EXCEPTION 'TREASURY_BRIDGE_DISABLED_CLAIM'; END IF;
END;
$denied$;
RESET ROLE;
"""


def make_forward(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid Treasury bridge commit")
    raw = read(commit, PATH)
    if digest(raw) != PINNED:
        raise ValueError("Treasury bridge source drift")
    return (
        "BEGIN;\n"
        + SETUP
        + BASE
        + SCHEDULER_POST
        + ABSENT
        + raw.decode()
        + POST
        + DENIAL
        + BASE
        + SCHEDULER_POST
        + "COMMIT;\n"
    )


def make_readback():
    return "BEGIN READ ONLY;\n" + SETUP + BASE + SCHEDULER_POST + POST + DENIAL + "ROLLBACK;\n"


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
        or not HEX.fullmatch(candidate)
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["activation_allowed"] is not False
        or any(
            not HEX.fullmatch(evidence[k])
            for k in ("bronze_catalog_sha256", "core_catalog_sha256", "legacy_catalog_sha256")
        )
    ):
        raise ValueError("Treasury bridge release identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Treasury bridge evidence freshness")
    api = evidence["api_config"]
    if (
        api["source"] not in {"DASHBOARD", "MANAGEMENT_API"}
        or set(api["exposed_schemas"]) != {"public", "graphql_public"}
        or not isinstance(api["evidence_ref"], str)
        or not api["evidence_ref"].strip()
    ):
        raise ValueError("Treasury bridge private schema exposure unverified")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Treasury bridge private review references")
