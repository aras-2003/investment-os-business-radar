"""Generate insert-only replay SQL from validated exact capture bytes."""

from datetime import datetime, timezone

from scripts.bls_history_candidate import URL, make_candidate
from scripts.bls_history_replay import HEX, PROFILE, TABLE
from scripts.release_evidence import digest
from scripts.shared_bronze_release import CATALOG


def expected_rows(captures):
    return [
        (digest(raw), datetime.fromisoformat(stamp).astimezone(timezone.utc).isoformat(), len(raw))
        for raw, stamp in captures
    ]


def replay_sql(captures, fingerprint):
    make_candidate(captures)
    if not HEX.fullmatch(fingerprint):
        raise ValueError("Invalid catalog digest")
    rows = expected_rows(captures)
    values = ",\n".join(
        f"('{stamp}'::timestamptz,decode('{raw.hex()}','hex'))"
        for (raw, _), (_, stamp, _) in zip(captures, rows, strict=True)
    )
    expected = ",\n".join(f"('{h}','{stamp}'::timestamptz,{size})" for h, stamp, size in rows)
    return f"""BEGIN;
SET LOCAL search_path=pg_catalog;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='60s';
LOCK TABLE {TABLE} IN SHARE ROW EXCLUSIVE MODE;
DO $guard$
BEGIN
    IF current_user <> 'postgres' OR current_database() <> 'postgres'
        OR ({CATALOG}) IS DISTINCT FROM '{fingerprint}'
        OR NOT pg_try_advisory_xact_lock(hashtextextended('br.bls.history.replay',0))
        OR NOT (SELECT relrowsecurity FROM pg_class WHERE oid='{TABLE}'::regclass)
        OR EXISTS (SELECT 1 FROM pg_roles r WHERE r.rolname IN ('anon','authenticated','service_role')
            AND (has_table_privilege(r.oid,'{TABLE}',
                'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                OR has_any_column_privilege(r.oid,'{TABLE}','SELECT,INSERT,UPDATE,REFERENCES')))
    THEN RAISE EXCEPTION 'BLS_HISTORY_TARGET_DRIFT'; END IF;
END;
$guard$;
INSERT INTO {TABLE}(source_profile,source_url,retrieved_at,media_type,parser_version,body)
SELECT '{PROFILE}','{URL}',v.stamp,'application/json','1.0.0',v.body
FROM (VALUES {values}) v(stamp,body)
ON CONFLICT (source_profile,body_sha256) DO NOTHING;
DO $verify$
BEGIN
    IF (SELECT count(*) FROM {TABLE} WHERE source_profile='{PROFILE}') <> 3
        OR EXISTS (SELECT 1 FROM (VALUES {expected}) e(hash,stamp,bytes)
            WHERE NOT EXISTS (SELECT 1 FROM {TABLE} c
                WHERE c.source_profile='{PROFILE}' AND c.source_url='{URL}'
                    AND c.media_type='application/json' AND c.parser_version='1.0.0'
                    AND c.body_sha256=e.hash AND encode(sha256(c.body),'hex')=e.hash
                    AND c.retrieved_at=e.stamp AND octet_length(c.body)=e.bytes
                    AND c.recorded_at>=c.retrieved_at))
    THEN RAISE EXCEPTION 'BLS_HISTORY_READBACK_MISMATCH'; END IF;
END;
$verify$;
COMMIT;
"""


READBACK = f"""SELECT jsonb_agg(jsonb_build_array(body_sha256,
    to_char(retrieved_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US') || '+00:00',
    octet_length(body)) ORDER BY body_sha256)
FROM {TABLE} WHERE source_profile='{PROFILE}';"""
