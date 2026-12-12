"""Create-only shared Bronze package, bound to exact-main TEST evidence."""

import json
import re
from datetime import datetime

from scripts.release_evidence import LEDGER, SHA, digest, read_commit_file

MIGRATIONS = ("BR-B-SHARED-01", "BR-B-SHARED-02", "BR-B-SHARED-03", "BR-B-SHARED-04")
PATHS = tuple(f"business-radar/bronze/shared/capture_schema_v{i}.sql" for i in range(1, 5))
HEX = re.compile(r"[0-9a-f]{64}")
REVIEWS = {
    "test_catalog_and_rollback",
    "exact_main_artifact",
    "production_absence_and_schema_owner",
    "source_scope_and_retention",
    "application_release_admission",
}

CATALOG = """SELECT encode(sha256(convert_to(jsonb_build_object(
    'owner', c.relowner::regrole::text, 'kind', c.relkind,
    'rls', c.relrowsecurity, 'force_rls', c.relforcerowsecurity,
    'acl', coalesce((SELECT jsonb_agg(jsonb_build_array(
        a.grantor::regrole::text, a.grantee::regrole::text,
        a.privilege_type, a.is_grantable) ORDER BY a.grantor::regrole::text,
        a.grantee::regrole::text, a.privilege_type, a.is_grantable)
        FROM aclexplode(coalesce(c.relacl, acldefault('r', c.relowner))) a), '[]'::jsonb),
    'columns', (SELECT jsonb_agg(jsonb_build_array(
        a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull,
        a.attgenerated, a.attidentity, pg_get_expr(d.adbin, d.adrelid))
        ORDER BY a.attnum) FROM pg_attribute a LEFT JOIN pg_attrdef d
        ON d.adrelid = a.attrelid AND d.adnum = a.attnum
        WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped),
    'constraints', (SELECT jsonb_agg(jsonb_build_array(
        x.conname, x.convalidated, pg_get_constraintdef(x.oid))
        ORDER BY x.conname) FROM pg_constraint x WHERE x.conrelid = c.oid),
    'indexes', (SELECT jsonb_agg(jsonb_build_array(
        pg_get_indexdef(i.indexrelid), i.indisvalid, i.indisready)
        ORDER BY i.indexrelid::regclass::text)
        FROM pg_index i WHERE i.indrelid = c.oid),
    'policies', (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid),
    'triggers', (SELECT count(*) FROM pg_trigger t WHERE t.tgrelid = c.oid AND NOT t.tgisinternal),
    'client_access', (SELECT bool_or(has_table_privilege(r.oid, c.oid,
        'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
        OR has_any_column_privilege(r.oid, c.oid, 'SELECT,INSERT,UPDATE,REFERENCES'))
        FROM pg_roles r WHERE r.rolname IN ('anon','authenticated','service_role'))
)::text, 'UTF8')), 'hex')
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'investment_os_internal' AND c.relname = 'br_bronze_capture_v1'"""
GUARD = """BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
SELECT set_config('br.release.expected_fingerprint', :'expected_fingerprint', true);
DO $guard$
BEGIN
    IF current_user <> 'postgres' OR current_database() <> 'postgres'
        OR NOT EXISTS (SELECT 1 FROM pg_namespace
            WHERE nspname = 'investment_os_internal' AND nspowner = current_user::regrole)
        OR (SELECT count(*) FROM pg_roles
            WHERE rolname IN ('anon','authenticated','service_role')) <> 3
        OR to_regclass('investment_os_internal.br_bronze_capture_v1') IS NOT NULL
        OR current_setting('br.release.expected_fingerprint') !~ '^[0-9a-f]{64}$'
        OR NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.bronze.release', 0))
    THEN RAISE EXCEPTION 'SHARED_BRONZE_TARGET_DRIFT'; END IF;
END;
$guard$;
"""
POST = f"""DO $verify$
BEGIN
    IF ({CATALOG}) IS DISTINCT FROM current_setting('br.release.expected_fingerprint')
        OR EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_capture_v1)
        OR NOT (SELECT relrowsecurity FROM pg_class
            WHERE oid = 'investment_os_internal.br_bronze_capture_v1'::regclass)
        OR EXISTS (SELECT 1 FROM pg_roles r WHERE r.rolname IN ('anon','authenticated','service_role')
            AND (has_table_privilege(r.oid, 'investment_os_internal.br_bronze_capture_v1',
                'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                OR has_any_column_privilege(r.oid, 'investment_os_internal.br_bronze_capture_v1',
                'SELECT,INSERT,UPDATE,REFERENCES')))
    THEN RAISE EXCEPTION 'SHARED_BRONZE_POSTCONDITION'; END IF;
END;
$verify$;
COMMIT;
"""


def make_forward(commit, read_file=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid commit")
    ledger = json.loads(read_file(commit, LEDGER))
    if ledger.get("scope") != "PUBLIC_TEST_REHEARSAL_ONLY":
        raise ValueError("Wrong migration ledger scope")
    rows = [row for row in ledger["migrations"] if row["id"].startswith("BR-B-SHARED-")]
    # This create-only package is pinned to v1-v4. Later registered scopes
    # must have their own reviewed incremental package, never ride this one.
    if tuple(row["id"] for row in rows[: len(MIGRATIONS)]) != MIGRATIONS or any(
        row["id"] in MIGRATIONS for row in rows[len(MIGRATIONS) :]
    ):
        raise ValueError("Shared Bronze migration identity")
    rows = rows[: len(MIGRATIONS)]
    sources = []
    for index, (row, path) in enumerate(zip(rows, PATHS, strict=True)):
        body = read_file(commit, path)
        if (
            row["path"] != path
            or row["status"] != "TEST_ONLY"
            or row["depends_on"] != list(MIGRATIONS[index - 1 : index] if index else ())
            or not 0 < len(body) <= 8192
            or digest(body) != row["sha256"]
        ):
            raise ValueError("Shared Bronze migration mismatch")
        sources.append(body.decode())
    return GUARD + "\n".join(sources) + POST


def verify(repo, commit, run_id):
    from scripts.release_evidence import verify_main

    verify_main(repo, commit, run_id)
    return digest(make_forward(commit).encode())


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != "BRONZE_PRODUCTION_RELEASE_V1"
        or evidence["commit"] != commit
        or evidence["candidate_sha256"] != candidate
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or not HEX.fullmatch(evidence["test_catalog_sha256"])
    ):
        raise ValueError("Shared Bronze private identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Shared Bronze private evidence freshness")
    reviews = evidence["reviews"]
    if set(reviews) != REVIEWS or not all(
        isinstance(value, str) and value.strip() for value in reviews.values()
    ):
        raise ValueError("Shared Bronze private reviews")
