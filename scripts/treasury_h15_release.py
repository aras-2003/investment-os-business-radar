"""Create-only H.15 reconciliation release; reuse verified Treasury Silver guards."""

from scripts import treasury_silver_release as silver
from scripts.check_control_runtime import PROFILES
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main
from scripts.treasury_warsaw_release import function_guard

PACKAGE = "TREASURY_H15"
SCOPE = "TREASURY_H15_PRODUCTION_RELEASE_V1"
PROFILE = "bounded_treasury_h15_reconcile_v1"
SIGNATURE = PROFILES[PROFILE]["implementation"] + "(uuid,timestamptz)"
REVIEWS = silver.REVIEWS
INDICATORS_CATALOG = silver.CATALOG.replace("investment_os_internal", "public").replace(
    "br_bronze_capture_v1", "market_indicators"
)
OBSERVATIONS_CATALOG = INDICATORS_CATALOG.replace("market_indicators", "market_observations")
EXTRA_SETTINGS = {
    "indicators_catalog": "indicators_catalog_sha256",
    "observations_catalog": "observations_catalog_sha256",
    "summary_hash": "comparison_summary_sha256",
}
SETTINGS = silver.SETTINGS | EXTRA_SETTINGS
SETUP = silver.SETUP + "".join(
    f"SELECT set_config('br.h15.{key}', :'{key}', true);\n" for key in EXTRA_SETTINGS
)
BASE = f"""DO $h15_guard$
BEGIN
    IF ({INDICATORS_CATALOG}) IS DISTINCT FROM current_setting('br.h15.indicators_catalog')
        OR ({OBSERVATIONS_CATALOG}) IS DISTINCT FROM current_setting('br.h15.observations_catalog')
    THEN RAISE EXCEPTION 'TREASURY_H15_TARGET_DRIFT'; END IF;
END;
$h15_guard$;
"""
ABSENT = f"SELECT to_regprocedure('{SIGNATURE}') IS NULL;"
BEFORE = f"""DO $h15_before$
BEGIN
    IF to_regprocedure('{SIGNATURE}') IS NOT NULL
        OR NOT pg_try_advisory_xact_lock(hashtextextended('br.treasury.h15.release',0))
    THEN RAISE EXCEPTION 'TREASURY_H15_EXISTS_OR_LOCKED'; END IF;
END;
$h15_before$;
"""
PARITY = """DO $h15_parity$
DECLARE
    e record;
    f jsonb;
    j jsonb;
BEGIN
    SELECT a.execution_id,a.finished_at,c.capture_id,c.body_sha256 INTO STRICT e
    FROM investment_os_internal.br_control_execution_v1 a
    JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=a.result_ref
    WHERE a.execution_id=current_setting('br.silver.execution_id')::uuid;
    f:=investment_os_internal.br_silver_treasury_facts_v1(e.capture_id,e.finished_at);
    j:=investment_os_internal.br_silver_treasury_h15_reconcile_v1(e.capture_id,e.finished_at);
    IF j->>'capture_id' IS DISTINCT FROM e.capture_id::text
        OR j->>'capture_sha256' IS DISTINCT FROM e.body_sha256
        OR j->'canonical_ingest_authorized' IS DISTINCT FROM 'false'::jsonb
        OR j->'point_in_time_certified' IS DISTINCT FROM 'false'::jsonb
        OR (j->>'comparison_as_of')::timestamptz IS DISTINCT FROM e.finished_at
        OR jsonb_array_length(j->'comparison') IS DISTINCT FROM jsonb_array_length(f->'facts')
        OR encode(sha256(convert_to((j->'summary')::text,'UTF8')),'hex')
            IS DISTINCT FROM current_setting('br.h15.summary_hash')
        OR j IS DISTINCT FROM investment_os_internal.br_silver_treasury_h15_reconcile_v1(
            e.capture_id,e.finished_at)
        OR EXISTS (
            (SELECT z->>'observation_date',z->>'comparison_code',(z->>'observed_value')::numeric
             FROM jsonb_array_elements(f->'facts') z
             EXCEPT ALL
             SELECT z->>'observation_date',z->>'indicator_code',(z->>'treasury_value')::numeric
             FROM jsonb_array_elements(j->'comparison') z)
            UNION ALL
            (SELECT z->>'observation_date',z->>'indicator_code',(z->>'treasury_value')::numeric
             FROM jsonb_array_elements(j->'comparison') z
             EXCEPT ALL
             SELECT z->>'observation_date',z->>'comparison_code',(z->>'observed_value')::numeric
             FROM jsonb_array_elements(f->'facts') z))
    THEN RAISE EXCEPTION 'TREASURY_H15_RELEASE_PARITY'; END IF;
END;
$h15_parity$;
"""


def sources(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid Treasury H15 commit")
    item = PROFILES[PROFILE]
    raw = read(commit, item["source"])
    if digest(raw) != item["sha256"]:
        raise ValueError("Treasury H15 source drift")
    return raw.decode()


def baseline(commit, read):
    return silver.post(silver.sources(commit, read)) + BASE


def post(commit, read, ddl):
    return baseline(commit, read) + function_guard(ddl, SIGNATURE, "s") + PARITY


def make_forward(commit, read=read_commit_file):
    ddl = sources(commit, read)
    return (
        "BEGIN ISOLATION LEVEL REPEATABLE READ;\n"
        + SETUP
        + baseline(commit, read)
        + BEFORE
        + ddl
        + post(commit, read, ddl)
        + "COMMIT;\n"
    )


def make_readback(commit, read=read_commit_file):
    return "BEGIN READ ONLY;\n" + SETUP + post(commit, read, sources(commit, read)) + "ROLLBACK;\n"


def candidate_digest(commit):
    return digest((make_forward(commit) + make_readback(commit)).encode())


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    if evidence["scope"] != SCOPE or any(
        not silver.HEX.fullmatch(evidence[k]) for k in EXTRA_SETTINGS.values()
    ):
        raise ValueError("Treasury H15 evidence identity")
    silver.validate_evidence(evidence | {"scope": silver.SCOPE}, commit, candidate, now)
