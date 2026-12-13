"""Create-only Treasury Gold/report context package; no shared runtime changes."""

from scripts import treasury_h15_release as h15
from scripts.check_control_runtime import PROFILES
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main
from scripts.treasury_warsaw_release import function_guard

PACKAGE = "TREASURY_GOLD"
SCOPE = "TREASURY_GOLD_CONTEXT_PRODUCTION_RELEASE_V1"
PROFILES_IN_ORDER = (
    "bounded_treasury_gold_context_v1",
    "bounded_treasury_report_context_v1",
)
SIGNATURES = (
    PROFILES[PROFILES_IN_ORDER[0]]["implementation"] + "(uuid,timestamptz)",
    PROFILES[PROFILES_IN_ORDER[1]]["implementation"] + "(timestamptz)",
)
SETTINGS = h15.SETTINGS
REVIEWS = h15.REVIEWS
ABSENT = "SELECT " + " AND ".join(f"to_regprocedure('{s}') IS NULL" for s in SIGNATURES) + ";"
BEFORE = (
    "DO $gold_before$ BEGIN IF NOT ("
    + ABSENT.removeprefix("SELECT ").removesuffix(";")
    + ") OR NOT pg_try_advisory_xact_lock(hashtextextended('br.treasury.gold.release',0)) "
    "THEN RAISE EXCEPTION 'TREASURY_GOLD_EXISTS_OR_LOCKED'; END IF; END; $gold_before$;\n"
)
PARITY = """DO $gold_parity$
DECLARE
    e record;
    s jsonb;
    h jsonb;
    g jsonb;
    b jsonb;
    d date;
    expected jsonb;
BEGIN
    SELECT a.execution_id,a.finished_at,c.capture_id,c.body_sha256 INTO STRICT e
    FROM investment_os_internal.br_control_execution_v1 a
    JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=a.result_ref
    WHERE a.execution_id=current_setting('br.silver.execution_id')::uuid;
    s:=investment_os_internal.br_silver_treasury_spreads_v1(e.capture_id,e.finished_at);
    h:=investment_os_internal.br_silver_treasury_h15_reconcile_v1(e.capture_id,e.finished_at);
    g:=investment_os_internal.br_gold_treasury_curve_context_v1(e.capture_id,e.finished_at);
    b:=investment_os_internal.br_control_treasury_report_context_v1(e.finished_at);
    SELECT max((z->>'observation_date')::date) INTO d FROM jsonb_array_elements(s->'spreads') z;
    WITH pairs AS (
        SELECT z->>'spread_code' AS code,z->'observed_value' AS val,
            CASE z->>'spread_code' WHEN '10Y_MINUS_2Y' THEN 'DR_RAW_TSY_2Y'
                WHEN '10Y_MINUS_3M' THEN 'DR_RAW_TSY_3M' END AS short_code
        FROM jsonb_array_elements(s->'spreads') z WHERE (z->>'observation_date')::date=d
    ), classified AS (
        SELECT p.*,q.legs,q.exact_count,q.missing_count,q.bad_count,q.lineage
        FROM pairs p CROSS JOIN LATERAL (
            SELECT count(*) legs,count(*) FILTER(WHERE v->>'status'='EXACT') exact_count,
                count(*) FILTER(WHERE v->>'status'='MISSING_H15') missing_count,
                count(*) FILTER(WHERE v->>'status' NOT IN ('EXACT','MISSING_H15')) bad_count,
                jsonb_agg(v ORDER BY v->>'indicator_code') lineage
            FROM jsonb_array_elements(h->'comparison') v
            WHERE (v->>'observation_date')::date=d
              AND v->>'indicator_code' IN ('DR_RAW_TSY_10Y',p.short_code)
        ) q
    )
    SELECT jsonb_agg(jsonb_build_object('spread_code',code,'value_pp',val,
        'observation_date',d,'h15_legs',lineage,'strict_qualified',false,'included_in_mss',false,
        'status',CASE WHEN val IS NULL OR val='null'::jsonb OR legs<>2
            OR (e.finished_at AT TIME ZONE 'UTC')::date<d THEN 'DATA_GAP'
            WHEN (e.finished_at AT TIME ZONE 'UTC')::date-d>5 THEN 'STALE'
            WHEN bad_count>0 THEN 'H15_QUALITY_GAP' WHEN exact_count=2 THEN 'CORROBORATED_CONTEXT'
            WHEN missing_count>0 THEN 'H15_PENDING' ELSE 'DATA_GAP' END) ORDER BY code)
    INTO expected FROM classified;
    IF d IS NULL OR jsonb_array_length(expected) IS DISTINCT FROM 2
        OR g->'metrics' IS DISTINCT FROM expected
        OR g->>'capture_id' IS DISTINCT FROM e.capture_id::text
        OR g->>'capture_sha256' IS DISTINCT FROM e.body_sha256
        OR g->'comparison_summary' IS DISTINCT FROM h->'summary'
        OR g->'canonical_ingest_authorized' IS DISTINCT FROM 'false'::jsonb
        OR g->'point_in_time_certified' IS DISTINCT FROM 'false'::jsonb
        OR g->'automatic_signal_authorized' IS DISTINCT FROM 'false'::jsonb
        OR g->'included_in_mss' IS DISTINCT FROM 'false'::jsonb
        OR b->>'status' IS DISTINCT FROM 'AVAILABLE_NONCANONICAL'
        OR b->>'execution_id' IS DISTINCT FROM e.execution_id::text
        OR (b->>'available_at')::timestamptz IS DISTINCT FROM e.finished_at
        OR (b->>'as_of')::timestamptz IS DISTINCT FROM e.finished_at
        OR b->'execution_bound' IS DISTINCT FROM 'true'::jsonb
        OR b->'included_in_mss' IS DISTINCT FROM 'false'::jsonb
        OR b->'context' IS DISTINCT FROM g
        OR b IS DISTINCT FROM investment_os_internal.br_control_treasury_report_context_v1(e.finished_at)
    THEN RAISE EXCEPTION 'TREASURY_GOLD_RELEASE_PARITY'; END IF;
END;
$gold_parity$;
"""


def sources(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid Treasury Gold commit")
    result = []
    for profile in PROFILES_IN_ORDER:
        item = PROFILES[profile]
        raw = read(commit, item["source"])
        if digest(raw) != item["sha256"]:
            raise ValueError("Treasury Gold source drift")
        result.append(raw.decode())
    return result


def baseline(commit, read):
    return h15.post(commit, read, h15.sources(commit, read))


def post(commit, read, items):
    return (
        baseline(commit, read)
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
        + h15.SETUP
        + baseline(commit, read)
        + BEFORE
        + "\n".join(items)
        + post(commit, read, items)
        + "COMMIT;\n"
    )


def make_readback(commit, read=read_commit_file):
    return (
        "BEGIN READ ONLY;\n" + h15.SETUP + post(commit, read, sources(commit, read)) + "ROLLBACK;\n"
    )


def candidate_digest(commit):
    return digest((make_forward(commit) + make_readback(commit)).encode())


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    if evidence["scope"] != SCOPE:
        raise ValueError("Treasury Gold evidence scope")
    h15.validate_evidence(evidence | {"scope": h15.SCOPE}, commit, candidate, now)
