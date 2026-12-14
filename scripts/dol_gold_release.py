"""Create-only DOL historical Gold package; no scheduler or canonical mutation."""

import json
import re
from datetime import datetime

from scripts.check_control_runtime import PROFILES
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main
from scripts.shared_bronze_release import CATALOG
from scripts.treasury_warsaw_release import function_guard

PACKAGE = "DOL_GOLD"
SCOPE = "DOL_HISTORY_GOLD_PRODUCTION_RELEASE_V1"
PROFILE = "bounded_dol_gold_history_context_v1"
BRONZE = "investment_os_internal.br_bronze_capture_v1"
SILVER = "investment_os_internal.br_dol_history_silver_v1"
FUNCTION = "investment_os_internal.br_gold_dol_history_context_v1"
SIGNATURE = FUNCTION + "(timestamptz)"
MIGRATION = "BR-G-DOL-HISTORY-01"
LEDGER = "architecture/migrations.json"
REGISTRY = "architecture/processes.json"
HEX = re.compile(r"[0-9a-f]{64}")
REVIEWS = {
    "exact_main_ci",
    "hosted_test_history_and_acl",
    "production_readonly_baseline",
    "noncanonical_history_scope",
}
SETTINGS = {
    "bronze_catalog": "bronze_catalog_sha256",
    "silver_catalog": "silver_catalog_sha256",
    "history_digest": "history_sha256",
    "history_as_of": "as_of",
}
SETUP = """SET LOCAL search_path=pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL DateStyle='ISO, YMD';
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='60s';
"""
for variable in SETTINGS:
    SETUP += f"SELECT set_config('br.dol_gold.{variable}', :'{variable}', true);\n"

SILVER_CATALOG = CATALOG.replace("br_bronze_capture_v1", "br_dol_history_silver_v1")
HISTORY = f"""SELECT encode(sha256(convert_to(jsonb_agg(jsonb_build_array(
    to_jsonb(s),b.body_sha256,b.source_profile,b.retrieved_at)
    ORDER BY s.capture_id,s.observation_date)::text,'UTF8')),'hex')
FROM {SILVER} s JOIN {BRONZE} b USING(capture_id)"""
SNAPSHOT = f"""SELECT jsonb_build_object(
    'bronze_catalog_sha256',({CATALOG}),
    'silver_catalog_sha256',({SILVER_CATALOG}),
    'history_sha256',({HISTORY}),
    'rows',count(*),'captures',count(DISTINCT b.body_sha256),
    'weeks',count(DISTINCT s.observation_date),
    'target_weeks',count(DISTINCT s.observation_date) FILTER (
        WHERE s.observation_date BETWEEN DATE '2024-12-14' AND DATE '2026-11-28'),
    'first_week',min(s.observation_date),'last_week',max(s.observation_date),
    'qualified_rows',count(*) FILTER (
        WHERE b.source_profile='DOL_CLAIMS_HISTORY_PDF_V1'
        AND s.scope='DOL_DATED_HISTORY_RESEARCH_ONLY'
        AND s.indicator_code='DR_RAW_CLAIMS_MA4' AND s.unit='PERSONS'
        AND NOT s.point_in_time_certified AND NOT s.canonical_ingest_authorized
        AND s.observed_value>0 AND s.published_at<=b.retrieved_at),
    'gold_absent',to_regprocedure('{SIGNATURE}') IS NULL)
FROM {SILVER} s JOIN {BRONZE} b USING(capture_id)"""
BASELINE = f"""DO $baseline$
DECLARE e jsonb;
BEGIN
    e:=({SNAPSHOT});
    IF current_user<>'postgres' OR current_database()<>'postgres'
        OR (SELECT count(*) FROM pg_roles
            WHERE rolname IN ('anon','authenticated','service_role'))<>3
        OR e->>'bronze_catalog_sha256' IS DISTINCT FROM
            current_setting('br.dol_gold.bronze_catalog')
        OR e->>'silver_catalog_sha256' IS DISTINCT FROM
            current_setting('br.dol_gold.silver_catalog')
        OR e->>'history_sha256' IS DISTINCT FROM current_setting('br.dol_gold.history_digest')
        OR e->'rows' IS DISTINCT FROM '108'::jsonb
        OR e->'qualified_rows' IS DISTINCT FROM '108'::jsonb
        OR e->'captures' IS DISTINCT FROM '2'::jsonb
        OR e->'weeks' IS DISTINCT FROM '105'::jsonb
        OR e->'target_weeks' IS DISTINCT FROM '103'::jsonb
        OR e->>'first_week' IS DISTINCT FROM '2024-11-30'
        OR e->>'last_week' IS DISTINCT FROM '2026-11-28'
        OR (SELECT count(*) FROM {SILVER})<>108
        OR (SELECT count(*) FROM {BRONZE}
            WHERE source_profile='DOL_CLAIMS_HISTORY_PDF_V1')<>2
        OR (SELECT count(*) FROM pg_class WHERE oid IN (
            '{BRONZE}'::regclass,'{SILVER}'::regclass) AND relrowsecurity)<>2
        OR EXISTS (
            SELECT 1 FROM pg_roles r CROSS JOIN pg_class c
            WHERE r.rolname IN ('anon','authenticated','service_role')
            AND c.oid IN ('{BRONZE}'::regclass,'{SILVER}'::regclass)
            AND (has_table_privilege(r.oid,c.oid,
                'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                OR has_any_column_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,REFERENCES')))
        OR pg_database_size(current_database())>500000000
    THEN RAISE EXCEPTION 'DOL_GOLD_BASELINE_DRIFT'; END IF;
END;
$baseline$;
"""
BEFORE = f"""DO $before$
BEGIN
    IF to_regprocedure('{SIGNATURE}') IS NOT NULL
       OR NOT pg_try_advisory_xact_lock(hashtextextended('br.dol.gold.release',0))
    THEN RAISE EXCEPTION 'DOL_GOLD_EXISTS_OR_LOCKED'; END IF;
END;
$before$;
LOCK TABLE {BRONZE}, {SILVER} IN SHARE MODE;
"""
PARITY = f"""DO $parity$
DECLARE cutoff timestamptz:=current_setting('br.dol_gold.history_as_of')::timestamptz;
BEGIN
    IF NOT isfinite(cutoff)
        OR (SELECT count(*) FROM {FUNCTION}(cutoff))<>105
        OR (SELECT count(value) FROM {FUNCTION}(cutoff))<>101
        OR (SELECT count(DISTINCT observation_date) FROM {FUNCTION}(cutoff))<>105
        OR EXISTS (SELECT 1 FROM {FUNCTION}(cutoff)
            WHERE point_in_time_certified OR included_in_mss OR as_of<>cutoff
            OR metric_code<>'claims_ma4_change4w' OR unit<>'PERCENT')
        OR EXISTS (SELECT 1 FROM {FUNCTION}(TIMESTAMPTZ '2024-12-01 00:00:00+00'))
        OR EXISTS (SELECT 1 FROM {FUNCTION}(NULL))
        OR EXISTS (
            WITH eligible AS (
                SELECT s.*,b.body_sha256,b.retrieved_at
                FROM {SILVER} s JOIN {BRONZE} b USING(capture_id)
                WHERE s.published_at<=cutoff AND b.retrieved_at<=cutoff
            ), newest AS (
                SELECT observation_date,max(published_at) AS published_at
                FROM eligible GROUP BY observation_date
            ), latest AS (
                SELECT e.* FROM eligible e JOIN newest n USING(observation_date,published_at)
            ), expected AS (
                SELECT a.observation_date,a.observed_value current_ma4,
                    b.observed_value previous_ma4,
                    100*(a.observed_value::numeric/nullif(b.observed_value,0)-1) AS value,
                    CASE WHEN b.capture_id IS NULL THEN 'NO_UNIQUE_EXACT_28_DAY_COMPARATOR'
                         ELSE 'AVAILABLE_HISTORY_NONCANONICAL' END AS status,
                    jsonb_build_object('current',jsonb_build_object(
                        'date',a.observation_date,'value',a.observed_value,'capture_id',a.capture_id,
                        'sha256',a.body_sha256,'published_at',a.published_at,'retrieved_at',a.retrieved_at),
                        'previous',CASE WHEN b.capture_id IS NOT NULL THEN jsonb_build_object(
                        'date',b.observation_date,'value',b.observed_value,'capture_id',b.capture_id,
                        'sha256',b.body_sha256,'published_at',b.published_at,'retrieved_at',b.retrieved_at)
                        END) AS lineage
                FROM latest a LEFT JOIN latest b ON b.observation_date=a.observation_date-28
            ), actual AS (
                SELECT observation_date,current_ma4,previous_ma4,value,status,lineage
                FROM {FUNCTION}(cutoff)
            )
            (SELECT * FROM expected EXCEPT ALL SELECT * FROM actual)
            UNION ALL
            (SELECT * FROM actual EXCEPT ALL SELECT * FROM expected)
        )
    THEN RAISE EXCEPTION 'DOL_GOLD_PARITY'; END IF;
END;
$parity$;
"""


def source(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid DOL Gold commit")
    item = PROFILES[PROFILE]
    raw = read(commit, item["source"])
    ledger = json.loads(read(commit, LEDGER))
    registry = json.loads(read(commit, REGISTRY))
    rows = [r for r in ledger["migrations"] if r["id"] == MIGRATION]
    contracts = [r for r in registry["processes"] if r["id"] == item["id"]]
    if (
        len(rows) != 1
        or len(contracts) != 1
        or rows[0]["path"] != item["source"]
        or rows[0]["sha256"] != item["sha256"]
        or rows[0]["depends_on"] != ["BR-S-DOL-HISTORY-01"]
        or rows[0]["status"] != "TEST_ONLY"
        or rows[0]["contract"] != contracts[0]
        or contracts[0]["test_profile"] != PROFILE
        or digest(raw) != item["sha256"]
        or digest(read(commit, item["test"])) != item["test_sha256"]
    ):
        raise ValueError("DOL Gold ledger or source drift")
    return raw.decode()


def post(sql):
    return BASELINE + function_guard(sql, SIGNATURE, "s") + PARITY


def make_forward(commit, read=read_commit_file, *, rollback=False):
    if type(rollback) is not bool:
        raise ValueError("Invalid rollback selector")
    sql = source(commit, read)
    return (
        "BEGIN ISOLATION LEVEL REPEATABLE READ;\n"
        + SETUP
        + BEFORE
        + BASELINE
        + sql
        + post(sql)
        + ("ROLLBACK;\n" if rollback else "COMMIT;\n")
    )


def make_readback(commit, read=read_commit_file):
    return "BEGIN READ ONLY;\n" + SETUP + post(source(commit, read)) + "ROLLBACK;\n"


def candidate_digest(commit, read=read_commit_file):
    material = (
        make_forward(commit, read)
        + make_forward(commit, read, rollback=True)
        + make_readback(commit, read)
    )
    return digest(material.encode())


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or evidence["commit"] != commit
        or not SHA.fullmatch(commit)
        or evidence["candidate_sha256"] != candidate
        or not HEX.fullmatch(candidate)
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or not isinstance(evidence["rulesets"], dict)
        or any(
            not HEX.fullmatch(evidence[k])
            for k in ("bronze_catalog_sha256", "silver_catalog_sha256", "history_sha256")
        )
    ):
        raise ValueError("DOL Gold evidence identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    cutoff = datetime.fromisoformat(evidence["as_of"])
    if (
        stamp.tzinfo is None
        or cutoff.tzinfo is None
        or not 0 <= (now - stamp).total_seconds() <= 86400
        or not 0 <= (stamp - cutoff).total_seconds() <= 86400
    ):
        raise ValueError("DOL Gold evidence freshness or cutoff")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
    ):
        raise ValueError("DOL Gold review references")
