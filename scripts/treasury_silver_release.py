"""Create-only, noncanonical Treasury Silver protected release."""

import re
from datetime import datetime
from uuid import UUID

from scripts.check_control_runtime import PROFILES
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main
from scripts.shared_bronze_release import CATALOG
from scripts.treasury_warsaw_release import function_guard

PACKAGE = "TREASURY_SILVER"
SCOPE = "TREASURY_SILVER_PRODUCTION_RELEASE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
PROFILES_IN_ORDER = (
    "bounded_treasury_silver_facts_v1",
    "bounded_treasury_silver_spreads_v1",
    "bounded_treasury_silver_binding_v1",
)
SIGNATURES = tuple(PROFILES[p]["implementation"] + "(uuid,timestamptz)" for p in PROFILES_IN_ORDER)
EXECUTION_CATALOG = CATALOG.replace("br_bronze_capture_v1", "br_control_execution_v1")
PARSER = "investment_os_internal.br_bronze_treasury_parse_snapshot_v1(text,date)"
PARSER_HASH = f"""SELECT encode(sha256(convert_to(
    pg_get_functiondef(to_regprocedure('{PARSER}')),'UTF8')),'hex')"""
SETTINGS = {
    "bronze_catalog": "bronze_catalog_sha256",
    "execution_catalog": "execution_catalog_sha256",
    "parser_hash": "parser_sha256",
    "capture_hash": "smoke_capture_sha256",
    "execution_id": "smoke_execution_id",
}
REVIEWS = {"exact_main", "hosted_test", "production_dependencies", "noncanonical_scope"}
SETUP = """SET LOCAL search_path=pg_catalog;
SET LOCAL lock_timeout='3s';
SET LOCAL statement_timeout='30s';
""" + "".join(f"SELECT set_config('br.silver.{key}', :'{key}', true);\n" for key in SETTINGS)
BASE = f"""DO $guard$
BEGIN
    IF current_user<>'postgres' OR current_database()<>'postgres'
        OR ({CATALOG}) IS DISTINCT FROM current_setting('br.silver.bronze_catalog')
        OR ({EXECUTION_CATALOG}) IS DISTINCT FROM current_setting('br.silver.execution_catalog')
        OR ({PARSER_HASH}) IS DISTINCT FROM current_setting('br.silver.parser_hash')
        OR (SELECT count(*) FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role'))<>3
        OR NOT EXISTS (
            SELECT 1 FROM investment_os_internal.br_control_execution_v1 e
            JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=e.result_ref
            WHERE e.execution_id=current_setting('br.silver.execution_id')::uuid
              AND e.process_id='B.TREASURY.CAPTURE.001' AND e.transport_kind='EDGE_CLAIM'
              AND e.state='SUCCEEDED' AND e.claimed_at IS NOT NULL AND e.reason IS NULL
              AND c.source_profile='US_TREASURY_STATIC'
              AND c.body_sha256=current_setting('br.silver.capture_hash')
              AND c.body_sha256=encode(sha256(c.body),'hex') AND c.recorded_at<=e.finished_at)
    THEN RAISE EXCEPTION 'TREASURY_SILVER_BASELINE'; END IF;
END;
$guard$;
"""
ABSENT = "SELECT " + " AND ".join(f"to_regprocedure('{s}') IS NULL" for s in SIGNATURES) + ";"
BEFORE = (
    "DO $before$ BEGIN IF NOT ("
    + ABSENT.removeprefix("SELECT ").removesuffix(";")
    + ") OR NOT pg_try_advisory_xact_lock(hashtextextended('br.treasury.silver.release',0)) "
    "THEN RAISE EXCEPTION 'TREASURY_SILVER_EXISTS_OR_LOCKED'; END IF; END; $before$;\n"
)
PARITY = """DO $parity$
DECLARE
    e record;
    b jsonb;
    expected_f jsonb;
    expected_s jsonb;
BEGIN
    SELECT a.execution_id,a.finished_at,c.capture_id,c.body_sha256,c.body INTO STRICT e
    FROM investment_os_internal.br_control_execution_v1 a
    JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=a.result_ref
    WHERE a.execution_id=current_setting('br.silver.execution_id')::uuid;
    b:=investment_os_internal.br_control_read_treasury_silver_v1(e.execution_id,e.finished_at);
    WITH decoded AS (
        SELECT to_date(x.d,'DD-MON-YY') AS day,x.y3m,x.y2y,x.y10y,x.y30y
        FROM XMLTABLE('/QR_BC_CM/LIST_G_WEEK_OF_MONTH/G_WEEK_OF_MONTH/LIST_G_NEW_DATE/G_NEW_DATE'
            PASSING XMLPARSE(DOCUMENT convert_from(e.body,'UTF8'))
            COLUMNS d text PATH 'BID_CURVE_DATE',
            y3m numeric PATH 'LIST_G_BC_CAT/G_BC_CAT/BC_3MONTH',
            y2y numeric PATH 'LIST_G_BC_CAT/G_BC_CAT/BC_2YEAR',
            y10y numeric PATH 'LIST_G_BC_CAT/G_BC_CAT/BC_10YEAR',
            y30y numeric PATH 'LIST_G_BC_CAT/G_BC_CAT/BC_30YEAR') x
    )
    SELECT
        (SELECT jsonb_agg(jsonb_build_array(day,v.code,v.value) ORDER BY day,v.ord)
         FROM decoded CROSS JOIN LATERAL (VALUES
            (1,'BC_3MONTH',y3m),(2,'BC_2YEAR',y2y),(3,'BC_10YEAR',y10y),(4,'BC_30YEAR',y30y)
         ) v(ord,code,value)),
        (SELECT jsonb_agg(jsonb_build_array(day,v.code,v.value) ORDER BY day,v.ord)
         FROM decoded CROSS JOIN LATERAL (VALUES
            (1,'10Y_MINUS_3M',y10y-y3m),(2,'10Y_MINUS_2Y',y10y-y2y)
         ) v(ord,code,value))
    INTO expected_f,expected_s;
    IF expected_f IS NULL OR expected_s IS NULL
        OR expected_f IS DISTINCT FROM (
            SELECT jsonb_agg(jsonb_build_array(j->'observation_date',j->'source_series_code',
                j->'observed_value') ORDER BY ord)
            FROM jsonb_array_elements(b->'facts') WITH ORDINALITY t(j,ord))
        OR expected_s IS DISTINCT FROM (
            SELECT jsonb_agg(jsonb_build_array(j->'observation_date',j->'spread_code',
                j->'observed_value') ORDER BY ord)
            FROM jsonb_array_elements(b->'spreads') WITH ORDINALITY t(j,ord))
        OR b->>'capture_id' IS DISTINCT FROM e.capture_id::text
        OR b->>'capture_sha256' IS DISTINCT FROM e.body_sha256
        OR b->>'execution_id' IS DISTINCT FROM e.execution_id::text
        OR b->'execution_bound' IS DISTINCT FROM 'true'::jsonb
        OR b->'published_at' IS DISTINCT FROM 'null'::jsonb
        OR b->'canonical_ingest_authorized' IS DISTINCT FROM 'false'::jsonb
        OR b->'point_in_time_certified' IS DISTINCT FROM 'false'::jsonb
        OR (b->>'available_at')::timestamptz IS DISTINCT FROM e.finished_at
    THEN RAISE EXCEPTION 'TREASURY_SILVER_RELEASE_PARITY'; END IF;
END;
$parity$;
"""


def sources(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid Treasury Silver commit")
    result = []
    for profile in PROFILES_IN_ORDER:
        item = PROFILES[profile]
        raw = read(commit, item["source"])
        if digest(raw) != item["sha256"]:
            raise ValueError("Treasury Silver source drift")
        result.append(raw.decode())
    return result


def post(items):
    return (
        BASE
        + "".join(
            function_guard(sql, signature, "s")
            for sql, signature in zip(items, SIGNATURES, strict=True)
        )
        + PARITY
    )


def make_forward(commit, read=read_commit_file):
    items = sources(commit, read)
    return (
        "BEGIN ISOLATION LEVEL REPEATABLE READ;\n"
        + SETUP
        + BASE
        + BEFORE
        + "\n".join(items)
        + post(items)
        + "COMMIT;\n"
    )


def make_readback(commit, read=read_commit_file):
    return "BEGIN READ ONLY;\n" + SETUP + post(sources(commit, read)) + "ROLLBACK;\n"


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
        or any(
            not HEX.fullmatch(evidence[k]) for k in SETTINGS.values() if k != "smoke_execution_id"
        )
        or str(UUID(evidence["smoke_execution_id"])) != evidence["smoke_execution_id"]
        or evidence["canonical_ingest_authorized"] is not False
    ):
        raise ValueError("Treasury Silver evidence identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Treasury Silver evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(v, str) and v.strip() for v in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Treasury Silver private reviews")
