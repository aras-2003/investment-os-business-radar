"""Protected research-only Gold view over the immutable Silver vintage."""

import json
from datetime import datetime

from scripts.bls_gold_math import compute
from scripts.bls_history_replay import HEX, SPEC, TABLE
from scripts.bls_silver_release import VIEW as SILVER
from scripts.release_evidence import SHA, digest, read_commit_file
from scripts.shared_bronze_release import CATALOG

VIEW = "investment_os_internal.br_bls_history_gold_v1"
DDL = "business-radar/gold/decision-radar/dr01/bls_history_research_v1.sql"
SOURCES = (
    DDL,
    SPEC,
    "scripts/bls_gold_math.py",
    "scripts/bls_gold_release.py",
    "scripts/deploy_bls_gold.py",
    "scripts/bls_history_candidate.py",
    "scripts/bls_history_replay.py",
    "scripts/bls_silver_release.py",
    "business-radar/silver/macroeconomics/bls/history_research_v1.sql",
    "scripts/shared_bronze_release.py",
    "scripts/deploy_nbp_cutover.py",
    "scripts/deploy_bls_cutover.py",
    "scripts/check_package_cd_protection.py",
    "scripts/release_packages.py",
    "scripts/private_release_registry.py",
    "scripts/package_cd.py",
    "scripts/check_bls_gold.py",
    ".github/workflows/package-production.yml",
)
REVIEWS = {"silver_identity", "test_parity_and_acl", "production_preflight", "research_scope"}
SILVER_FP = f"""SELECT encode(sha256(convert_to(
    jsonb_build_array(pg_get_viewdef(c.oid,false),c.reloptions,c.relowner::regrole::text,
        c.relacl)::text,'UTF8')),'hex')
FROM pg_class c WHERE c.oid=to_regclass('{SILVER}') AND c.relkind='v'"""
SUMMARY = f"""SELECT jsonb_object_agg(metric_code,jsonb_build_array(n,available,gap,warmup))
FROM (SELECT metric_code,count(*) n,count(value) available,
    count(*) FILTER(WHERE status='MISSING_MONTHS') gap,
    count(*) FILTER(WHERE status='INSUFFICIENT_HISTORY') warmup
    FROM {VIEW} GROUP BY metric_code) s"""
EXPECTED = {
    "payroll_ma3": [323, 321, 0, 2],
    "sahm_research": [323, 295, 14, 14],
    "unemployment_3m_delta": [323, 312, 6, 5],
    "unemployment_rate": [323, 322, 1, 0],
}


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid commit")
    hashes = {path: digest(read(commit, path)) for path in SOURCES}
    return digest(json.dumps(hashes, sort_keys=True).encode())


def verify(repo, commit, run_id):
    from scripts.release_evidence import verify_main

    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now, spec):
    if (
        evidence["scope"] != "BLS_GOLD_PRODUCTION_RELEASE_V1"
        or evidence["commit"] != commit
        or evidence["candidate_sha256"] != candidate
        or evidence["capture_commit"] != spec["capture_commit"]
        or not HEX.fullmatch(evidence["test_catalog_sha256"])
        or not HEX.fullmatch(evidence["silver_catalog_sha256"])
        or len(evidence["project_ref"]) != 20
    ):
        raise ValueError("Gold evidence identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Gold evidence freshness")
    if set(evidence["reviews"]) != REVIEWS or not all(
        isinstance(v, str) and v.strip() for v in evidence["reviews"].values()
    ):
        raise ValueError("Gold review identity")


def render(template, normalized, catalog, silver_catalog):
    if not HEX.fullmatch(catalog) or not HEX.fullmatch(silver_catalog):
        raise ValueError("Gold catalog identity")
    expected = compute(normalized)
    if len(expected) != 1292 or sum(x["value"] is not None for x in expected) != 1250:
        raise ValueError("Gold oracle coverage")
    payload = json.dumps(expected, separators=(",", ":")).encode().hex()
    summary = json.dumps(EXPECTED)
    return f"""BEGIN;
SET LOCAL search_path=pg_catalog,pg_temp;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='60s';
LOCK TABLE {TABLE} IN SHARE MODE;
DO $guard$
BEGIN
    IF current_user <> 'postgres' OR current_database() <> 'postgres'
        OR ({CATALOG}) IS DISTINCT FROM '{catalog}'
        OR ({SILVER_FP}) IS DISTINCT FROM '{silver_catalog}'
        OR to_regclass('{VIEW}') IS NOT NULL
        OR (SELECT count(*) FROM {SILVER}) <> 968
        OR NOT pg_try_advisory_xact_lock(hashtextextended('br.bls.gold.v1',0))
    THEN RAISE EXCEPTION 'BLS_GOLD_TARGET_DRIFT'; END IF;
END;
$guard$;
{template}
DO $verify$
BEGIN
    IF ({SUMMARY}) IS DISTINCT FROM '{summary}'::jsonb
        OR (SELECT count(DISTINCT (metric_code,observation_date)) FROM {VIEW}) <> 1292
        OR EXISTS (
            SELECT 1 FROM jsonb_to_recordset(convert_from(decode('{payload}','hex'),'UTF8')::jsonb)
                AS e(metric_code text,observation_date date,value numeric,unit text,status text,
                    required integer,available integer,missing_months date[],lineage jsonb,
                    sahm_threshold_reached boolean)
            FULL JOIN {VIEW} v USING(metric_code,observation_date)
            WHERE e.metric_code IS NULL OR v.metric_code IS NULL
                OR e.value IS DISTINCT FROM v.value OR e.unit IS DISTINCT FROM v.unit
                OR e.status IS DISTINCT FROM v.status OR e.required IS DISTINCT FROM v.required
                OR e.available IS DISTINCT FROM v.available
                OR e.missing_months IS DISTINCT FROM v.missing_months
                OR e.sahm_threshold_reached IS DISTINCT FROM v.sahm_threshold_reached
                OR EXISTS (
                    SELECT 1 FROM jsonb_array_elements(e.lineage) WITH ORDINALITY a(x,n)
                    FULL JOIN jsonb_array_elements(v.lineage) WITH ORDINALITY b(y,n) USING(n)
                    WHERE a.x->>0 IS DISTINCT FROM b.y->>'date'
                        OR (a.x->>1)::numeric IS DISTINCT FROM (b.y->>'value')::numeric
                        OR nullif(a.x->2,'null'::jsonb) IS DISTINCT FROM
                           nullif(b.y->'capture_sha256','null'::jsonb)
                )
        )
        OR EXISTS (SELECT 1 FROM {VIEW} v
            CROSS JOIN LATERAL jsonb_array_elements(v.lineage) x
            WHERE x->>'value' IS NOT NULL AND (
                x->'capture_sha256' IS DISTINCT FROM (
                    SELECT jsonb_agg(b.body_sha256 ORDER BY b.body_sha256) FROM {TABLE} b
                    WHERE b.capture_id IN (
                        SELECT j::uuid FROM jsonb_array_elements_text(x->'capture_ids') j)
                )))
        OR EXISTS (SELECT 1 FROM {VIEW}
            WHERE point_in_time_certified OR included_in_mss
                OR scope <> 'BLS_LATEST_VINTAGE_RESEARCH_ONLY')
        OR EXISTS (SELECT 1 FROM pg_roles r WHERE r.rolname IN ('anon','authenticated','service_role')
            AND (has_table_privilege(r.oid,'{VIEW}',
                'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                OR has_any_column_privilege(r.oid,'{VIEW}','SELECT,INSERT,UPDATE,REFERENCES')))
        OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid='{VIEW}'::regclass
            AND relkind='v' AND 'security_invoker=true'=ANY(reloptions))
    THEN RAISE EXCEPTION 'BLS_GOLD_PARITY_OR_ACL'; END IF;
END;
$verify$;
COMMIT;
"""
