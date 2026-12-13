"""DOL_HISTORY protected release candidate renderer; no execution or credentials."""

import json

from scripts.dol_history_package import (
    CATALOG,
    HEX,
    PARSER,
    PROFILE,
    SILVER,
    TABLE,
    append_history,
    extend_scope,
    guard,
    scope_version,
    stage,
    verify_history,
)
from scripts.dol_history_replay import CAPTURES, sha256

SILVER_SHA = "03fe53cafd26e57eede9c5531849042f7d73757625f9f3daa4d43f63ca12c97e"
ARCHIVE_COMMIT = "a50222b56c6b08f85ca28339378dc335f0b63484"
MANIFEST_COMMIT = "6a7870dc610442c4e708015741e2ee6151416853"
STAMPS = ("2026-12-13T17:44:55.657Z", "2026-12-13T17:44:55.861Z")
SCOPE = "DOL_HISTORY_PRODUCTION_RELEASE_V1"


def validate_manifest(manifest):
    if (
        manifest["contract"] != "DOL_HISTORY_IMMUTABLE_REPLAY_INPUT_V1"
        or manifest["archive_commit"] != ARCHIVE_COMMIT
        or manifest["capture_profile_candidate"] != PROFILE
        or manifest["scope"] != "DOL_DATED_HISTORY_RESEARCH_ONLY"
        or manifest["canonical_ingest_authorized"] is not False
        or manifest["point_in_time_certified"] is not False
        or len(manifest["captures"]) != 2
    ):
        raise ValueError("DOL_HISTORY_MANIFEST_IDENTITY")
    for row, expected, stamp in zip(manifest["captures"], CAPTURES, STAMPS, strict=True):
        report, url, size, digest, rows_digest = expected
        day = report[0].isoformat()
        fields = {
            "release_date": day,
            "source_url": url,
            "bytes": size,
            "sha256": digest,
            "rows": 54,
            "rows_sha256": rows_digest,
            "retrieved_at": stamp,
            "published_at": day + "T13:30:00Z",
            "path": f"releases/evidence/dol/history/captures/{day}.pdf.b64",
        }
        if any(row.get(key) != value for key, value in fields.items()):
            raise ValueError("DOL_HISTORY_MANIFEST_CAPTURE")
    if manifest["expected"] != {
        "bytes": 1010283,
        "rows": 108,
        "target_weeks": 103,
        "target_start": "2024-12-14",
        "target_end": "2026-11-28",
    }:
        raise ValueError("DOL_HISTORY_MANIFEST_COVERAGE")


def readback_sql():
    return f"""SELECT jsonb_build_object(
    'bronze', (SELECT jsonb_agg(jsonb_build_array(
       source_url,body_sha256,octet_length(body),
       to_char(retrieved_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'),
       encode(sha256(body),'hex')) ORDER BY source_url)
       FROM {TABLE} WHERE source_profile='{PROFILE}'),
    'editions', (SELECT jsonb_agg(jsonb_build_array(
       release_date,source_url,body_sha256,n,digest) ORDER BY release_date,source_url) FROM (
       SELECT s.release_date,b.source_url,b.body_sha256,count(*) AS n,
       encode(sha256(convert_to(string_agg(
          to_char(s.observation_date,'YYYY-MM-DD')||'|'||s.observed_value::text,
          chr(10) ORDER BY s.observation_date),'UTF8')),'hex') AS digest
       FROM {SILVER} s JOIN {TABLE} b USING(capture_id)
       WHERE b.source_profile='{PROFILE}'
       GROUP BY s.release_date,b.source_url,b.body_sha256) e),
    'rows', (SELECT count(*) FROM {SILVER}),
    'weeks', (SELECT count(DISTINCT observation_date) FROM {SILVER}
       WHERE observation_date BETWEEN DATE '2024-12-14' AND DATE '2026-11-28'),
    'invalid', (SELECT count(*) FROM {SILVER} s JOIN {TABLE} b USING(capture_id)
       WHERE b.source_profile<>'{PROFILE}' OR s.point_in_time_certified
       OR s.canonical_ingest_authorized OR s.parser_commit<>'{PARSER}'
       OR s.published_at IS DISTINCT FROM
          (s.release_date+time '08:30') AT TIME ZONE 'America/New_York'),
    'etfiq_scope', (SELECT position('ETFIQ_COMPUTED_PAGE_V1' in pg_get_constraintdef(oid))>0
       FROM pg_constraint WHERE conrelid='{TABLE}'::regclass
       AND conname='capture_source_scope'),
    'silver_rls', (SELECT relrowsecurity FROM pg_class WHERE oid='{SILVER}'::regclass),
    'silver_client_access', EXISTS (SELECT 1 FROM pg_roles
       WHERE rolname IN ('anon','authenticated','service_role')
       AND (has_table_privilege(oid,'{SILVER}','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
         OR has_any_column_privilege(oid,'{SILVER}','SELECT,INSERT,UPDATE,REFERENCES'))),
    'catalog', ({CATALOG})
);"""


def expected_readback():
    return {
        "bronze": [
            [url, digest, size, stamp, digest]
            for (_, url, size, digest, _), stamp in zip(CAPTURES, STAMPS, strict=True)
        ],
        "editions": [
            [report[0].isoformat(), url, digest, 54, rows_digest]
            for report, url, _, digest, rows_digest in CAPTURES
        ],
        "rows": 108,
        "weeks": 103,
        "invalid": 0,
        "etfiq_scope": False,
        "silver_rls": True,
        "silver_client_access": False,
    }


def validate_readback(observed, catalog):
    if not HEX.fullmatch(catalog):
        raise ValueError("DOL_HISTORY_TARGET_CATALOG")
    if observed != dict(expected_readback(), catalog=catalog):
        raise ValueError("DOL_HISTORY_COMMITTED_READBACK")


def render(
    base, silver, captures, manifest, fingerprint, tick_digest, target_catalog, *, commit=False
):
    """Render exact v5-derived DOL-only variant. No incidental v6/v7 ETFIQ admission."""
    validate_manifest(manifest)
    if scope_version(base) != 5 or sha256(silver) != SILVER_SHA:
        raise ValueError("DOL_HISTORY_RELEASE_SCHEMA")
    if not HEX.fullmatch(target_catalog) or type(commit) is not bool:
        raise ValueError("DOL_HISTORY_TARGET_CATALOG")
    check = json.dumps(dict(expected_readback(), catalog=target_catalog), separators=(",", ":"))
    final_check = (
        "DO $release$ BEGIN IF ("
        + readback_sql().rstrip(";")
        + ") IS DISTINCT FROM '"
        + check
        + "'::jsonb "
        + "OR pg_database_size(current_database())>500000000 "
        + "THEN RAISE EXCEPTION 'DOL_HISTORY_RELEASE_READBACK'; END IF; END; $release$;\n"
    )
    return (
        "BEGIN;\n"
        + guard(fingerprint, tick_digest, "PROD_CANDIDATE", 5)
        + extend_scope(base)
        + silver.decode()
        + stage(captures, STAMPS)
        + append_history()
        + verify_history()
        + append_history()
        + verify_history()
        + final_check
        + ("COMMIT;\n" if commit else "ROLLBACK;\n")
    )
