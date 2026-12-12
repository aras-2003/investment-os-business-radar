"""Protected in-place, additive-only shared Bronze v4 to v5 upgrade."""

import json
import re
from datetime import datetime

from scripts.release_evidence import LEDGER, SHA, digest, read_commit_file, verify_main
from scripts.shared_bronze_release import CATALOG

PACKAGE = "BRONZE_SCOPE_V5"
SCOPE = "BRONZE_SCOPE_V5_PRODUCTION_RELEASE_V1"
PATH = "business-radar/bronze/shared/capture_schema_v5.sql"
MIGRATION = "BR-B-SHARED-05"
ARTIFACT_SHA = "7a4b7ceedb07a1085cc61d2b2b2142e52eb73834ae2a8b7f5fc5042d03a5223e"
BASELINE = "cfc83a9d055ea8fd8e4369acf6acedf122cc9b7c8ee111ac0f97de9484bd7e8e"
TARGET = "958281c94064fc261f1f534773a6b64855f99b371ddc8417d5bc3e433f3b27d6"
REVIEWS = {
    "exact_main_artifact",
    "test_catalog_and_rollback",
    "production_baseline",
    "preservation_and_scope",
}
TABLE = "investment_os_internal.br_bronze_capture_v1"
ROWS = f"""SELECT encode(sha256(convert_to(
    coalesce(jsonb_agg(jsonb_build_array(capture_id,source_profile,source_url,
      retrieved_at,recorded_at,media_type,parser_version,octet_length(body),
      body_sha256,encode(sha256(body),'hex')) ORDER BY capture_id)::text,'[]'),
    'UTF8')),'hex') FROM {TABLE}"""
SETUP = f"""SET LOCAL search_path=pg_catalog;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='60s';
LOCK TABLE {TABLE} IN ACCESS EXCLUSIVE MODE;
"""
PRE = f"""DO $guard$
BEGIN
    IF current_user <> 'postgres' OR current_database() <> 'postgres'
       OR ({CATALOG}) IS DISTINCT FROM '{BASELINE}'
       OR NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.bronze.release',0))
    THEN RAISE EXCEPTION 'BRONZE_V5_BASELINE_DRIFT'; END IF;
    IF EXISTS (SELECT 1 FROM {TABLE} WHERE body_sha256<>encode(sha256(body),'hex'))
    THEN RAISE EXCEPTION 'BRONZE_V5_INVALID_EXISTING_HASH'; END IF;
    PERFORM set_config('br.release.rows_before',({ROWS}),true);
END;
$guard$;
"""
POST = f"""DO $verify$
BEGIN
    IF ({CATALOG}) IS DISTINCT FROM '{TARGET}'
       OR ({ROWS}) IS DISTINCT FROM current_setting('br.release.rows_before')
       OR EXISTS (SELECT 1 FROM {TABLE} WHERE body_sha256<>encode(sha256(body),'hex'))
    THEN RAISE EXCEPTION 'BRONZE_V5_PRESERVATION'; END IF;
END;
$verify$;
"""


def make_forward(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid commit")
    raw = read(commit, PATH)
    ledger = json.loads(read(commit, LEDGER))
    matches = [r for r in ledger["migrations"] if r["id"] == MIGRATION]
    if (
        ledger["scope"] != "PUBLIC_TEST_REHEARSAL_ONLY"
        or len(matches) != 1
        or matches[0]["path"] != PATH
        or matches[0]["sha256"] != ARTIFACT_SHA
        or matches[0]["status"] != "TEST_ONLY"
        or matches[0]["depends_on"] != ["BR-B-SHARED-04"]
        or digest(raw) != ARTIFACT_SHA
    ):
        raise ValueError("Unqualified Bronze v5 bytes")
    return "BEGIN;\n" + SETUP + PRE + raw.decode() + POST + "COMMIT;\n"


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
        or not re.fullmatch(r"[0-9a-f]{64}", candidate)
        or evidence["candidate_sha256"] != candidate
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["baseline_catalog_sha256"] != BASELINE
        or evidence["test_catalog_sha256"] != TARGET
    ):
        raise ValueError("Bronze scope v5 evidence identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Bronze scope v5 evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(v, str) and v.strip() for v in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Bronze scope v5 evidence reviews")
