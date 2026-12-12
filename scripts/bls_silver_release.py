"""Protected research-only Silver view over immutable BLS Bronze captures."""

import json
from datetime import datetime

from scripts.bls_history_candidate import make_candidate
from scripts.bls_history_replay import HEX, SPEC, TABLE
from scripts.release_evidence import SHA, digest, read_commit_file
from scripts.shared_bronze_release import CATALOG

VIEW = "investment_os_internal.br_bls_history_silver_v1"
DDL = "business-radar/silver/macroeconomics/bls/history_research_v1.sql"
SOURCES = (
    DDL,
    SPEC,
    "scripts/bls_history_candidate.py",
    "scripts/bls_history_replay.py",
    "scripts/bls_silver_release.py",
    "scripts/deploy_bls_silver.py",
    "scripts/shared_bronze_release.py",
    "scripts/deploy_nbp_cutover.py",
    "scripts/deploy_bls_cutover.py",
    "scripts/check_package_cd_protection.py",
    "scripts/release_packages.py",
    "scripts/private_release_registry.py",
    "scripts/package_cd.py",
    "scripts/check_bls_silver.py",
    ".github/workflows/package-production.yml",
)
REVIEWS = {"bronze_identity", "test_parity_and_acl", "production_preflight", "research_scope"}
READBACK = f"""SELECT jsonb_agg(jsonb_build_array(indicator_code,observation_date,
    observed_value::text,unit,capture_sha256) ORDER BY indicator_code,observation_date)
FROM {VIEW};"""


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
        evidence["scope"] != "BLS_SILVER_PRODUCTION_RELEASE_V1"
        or evidence["commit"] != commit
        or evidence["candidate_sha256"] != candidate
        or evidence["capture_commit"] != spec["capture_commit"]
        or not HEX.fullmatch(evidence["test_catalog_sha256"])
        or len(evidence["project_ref"]) != 20
    ):
        raise ValueError("Silver evidence identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Silver evidence freshness")
    if set(evidence["reviews"]) != REVIEWS or not all(
        isinstance(v, str) and v.strip() for v in evidence["reviews"].values()
    ):
        raise ValueError("Silver review identity")


def render(template, captures, catalog):
    if not HEX.fullmatch(catalog) or template.count("__HASHES__") != 1:
        raise ValueError("Silver template or catalog")
    candidate = make_candidate(captures)
    hashes = [digest(raw) for raw, _ in captures]
    if len(set(hashes)) != 3:
        raise ValueError("Duplicate capture")
    ddl = template.replace("__HASHES__", ",".join(f"'{h}'" for h in hashes))
    expected = json.dumps(candidate["observations"], separators=(",", ":")).encode().hex()
    capture_values = ",".join(
        f"('{digest(raw)}','{datetime.fromisoformat(stamp).isoformat()}'::timestamptz,{len(raw)})"
        for raw, stamp in captures
    )
    return f"""BEGIN;
SET LOCAL search_path=pg_catalog,pg_temp;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='60s';
LOCK TABLE {TABLE} IN SHARE MODE;
DO $guard$
BEGIN
    IF current_user <> 'postgres' OR current_database() <> 'postgres'
        OR ({CATALOG}) IS DISTINCT FROM '{catalog}'
        OR to_regclass('{VIEW}') IS NOT NULL
        OR (SELECT count(*) FROM {TABLE} WHERE source_profile='BLS_EMP_HISTORY_V1') <> 3
        OR (SELECT count(*) FROM (VALUES {capture_values}) e(hash,stamp,bytes)
            JOIN {TABLE} b ON b.body_sha256=e.hash AND b.retrieved_at=e.stamp
            WHERE b.source_profile='BLS_EMP_HISTORY_V1' AND octet_length(b.body)=e.bytes
                AND encode(sha256(b.body),'hex')=e.hash) <> 3
        OR NOT pg_try_advisory_xact_lock(hashtextextended('br.bls.silver.v1',0))
    THEN RAISE EXCEPTION 'BLS_SILVER_TARGET_DRIFT'; END IF;
END;
$guard$;
{ddl}
DO $verify$
BEGIN
    IF (SELECT count(*) FROM {VIEW}) <> 968
        OR (SELECT count(DISTINCT (indicator_code,observation_date)) FROM {VIEW}) <> 968
        OR EXISTS (
            SELECT 1 FROM jsonb_to_recordset(convert_from(decode('{expected}','hex'),'UTF8')::jsonb)
                AS e(indicator_code text,observation_date date,value numeric,unit text,
                    capture_sha256 text[])
            FULL JOIN {VIEW} v USING(indicator_code,observation_date)
            WHERE e.value IS DISTINCT FROM v.observed_value OR e.unit IS DISTINCT FROM v.unit
                OR e.capture_sha256 IS DISTINCT FROM v.capture_sha256
        )
        OR EXISTS (SELECT 1 FROM {VIEW} v WHERE published_at IS NOT NULL
            OR point_in_time_certified OR canonical_ingest_authorized
            OR scope <> 'BLS_LATEST_VINTAGE_RESEARCH_ONLY'
            OR v.capture_sha256 IS DISTINCT FROM ARRAY(
                SELECT b.body_sha256 FROM {TABLE} b
                WHERE b.capture_id=ANY(v.capture_ids) ORDER BY b.body_sha256))
        OR EXISTS (SELECT 1 FROM pg_roles r WHERE r.rolname IN ('anon','authenticated','service_role')
            AND (has_table_privilege(r.oid,'{VIEW}',
                'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                OR has_any_column_privilege(r.oid,'{VIEW}','SELECT,INSERT,UPDATE,REFERENCES')))
        OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid='{VIEW}'::regclass
            AND relkind='v' AND 'security_invoker=true'=ANY(reloptions))
    THEN RAISE EXCEPTION 'BLS_SILVER_PARITY_OR_ACL'; END IF;
END;
$verify$;
COMMIT;
"""
