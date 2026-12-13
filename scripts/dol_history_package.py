"""DOL research history: bounded SQL candidate, not an admitted CD package."""

import re
from datetime import datetime, timezone

from scripts.dol_history_replay import CAPTURES, PROFILE, row_digest, sha256
from scripts.shared_bronze_release import CATALOG

TABLE = "investment_os_internal.br_bronze_capture_v1"
SILVER = "investment_os_internal.br_dol_history_silver_v1"
BASE_SCOPES = {
    5: "7a4b7ceedb07a1085cc61d2b2b2142e52eb73834ae2a8b7f5fc5042d03a5223e",
    6: "52137951a9c873c22725f2567bbda6772fcba1632959c3655a989f7ab712f75f",
}
HEX = re.compile(r"[0-9a-f]{64}")
PARSER = "264ab52443435cd90295f759c1c607147af664e3"
SCHEMA = f"""CREATE TABLE {SILVER} (
    capture_id uuid NOT NULL REFERENCES {TABLE}(capture_id),
    observation_date date NOT NULL CHECK (extract(isodow FROM observation_date)=6),
    observed_value integer NOT NULL CHECK (
        observed_value BETWEEN 1 AND 20000000 AND observed_value%250=0),
    release_date date NOT NULL CHECK (release_date>=observation_date),
    published_at timestamptz NOT NULL,
    indicator_code text NOT NULL DEFAULT 'DR_RAW_CLAIMS_MA4'
        CHECK (indicator_code='DR_RAW_CLAIMS_MA4'),
    unit text NOT NULL DEFAULT 'PERSONS' CHECK (unit='PERSONS'),
    scope text NOT NULL DEFAULT 'DOL_DATED_HISTORY_RESEARCH_ONLY'
        CHECK (scope='DOL_DATED_HISTORY_RESEARCH_ONLY'),
    point_in_time_certified boolean NOT NULL DEFAULT false CHECK (NOT point_in_time_certified),
    canonical_ingest_authorized boolean NOT NULL DEFAULT false CHECK (NOT canonical_ingest_authorized),
    parser_commit text NOT NULL CHECK (parser_commit='{PARSER}'),
    CHECK (published_at=(release_date+time '08:30') AT TIME ZONE 'America/New_York'),
    PRIMARY KEY (capture_id,observation_date)
);
ALTER TABLE {SILVER} ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON {SILVER} FROM PUBLIC, anon, authenticated, service_role;
"""


def scope_version(base):
    for version, digest in BASE_SCOPES.items():
        if sha256(base) == digest:
            return version
    raise ValueError("DOL_HISTORY_SCOPE_DRIFT")


def extend_scope(base):
    scope_version(base)
    if not base.endswith(b"    );\n"):
        raise ValueError("DOL_HISTORY_SCOPE_DRIFT")
    clauses = []
    for _, url, size, digest, _ in CAPTURES:
        clauses.append(
            f"(source_url = '{url}' AND octet_length(body) = {size} "
            f"AND encode(sha256(body), 'hex') = '{digest}')"
        )
    return (
        base.decode()[:-7]
        + f"""        OR (
            source_profile = '{PROFILE}'
            AND media_type = 'application/pdf'
            AND parser_version = '1.0.0'
            AND substring(body FROM 1 FOR 5) = decode('255044462d', 'hex')
            AND ({" OR ".join(clauses)})
        )
    );
"""
    )


def guard(fingerprint, tick_digest, target, version):
    if not HEX.fullmatch(fingerprint) or not HEX.fullmatch(tick_digest):
        raise ValueError("DOL_HISTORY_BASELINE_DIGEST")
    if target not in ("TEST", "PROD_CANDIDATE"):
        raise ValueError("DOL_HISTORY_TARGET")
    if version not in BASE_SCOPES:
        raise ValueError("DOL_HISTORY_SCOPE_DRIFT")
    etfiq_expected = "true" if version == 6 else "false"
    return f"""SET LOCAL search_path=pg_catalog;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='60s';
DO $guard$
BEGIN
    IF current_user<>'postgres' OR current_database()<>'postgres'
       OR NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.bronze.release',0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended('radar_runtime.dol_tick_v1',0))
    THEN RAISE EXCEPTION 'DOL_HISTORY_BUSY_OR_ROLE'; END IF;
END;
$guard$;
LOCK TABLE {TABLE} IN ACCESS EXCLUSIVE MODE;
DO $baseline$
BEGIN
    IF ({CATALOG}) IS DISTINCT FROM '{fingerprint}'
       OR encode(sha256(convert_to(pg_get_functiondef(
           'radar_runtime.dol_tick_v1()'::regprocedure),'UTF8')),'hex')
           IS DISTINCT FROM '{tick_digest}'
       OR (SELECT position('ETFIQ_COMPUTED_PAGE_V1' in pg_get_constraintdef(oid))>0
           FROM pg_constraint WHERE conrelid='{TABLE}'::regclass
           AND conname='capture_source_scope') IS DISTINCT FROM {etfiq_expected}
       OR pg_database_size(current_database())>490000000
       OR to_regclass('{SILVER}') IS NOT NULL
       OR EXISTS (SELECT 1 FROM {TABLE} WHERE source_profile='{PROFILE}')
    THEN RAISE EXCEPTION 'DOL_HISTORY_BASELINE'; END IF;
END;
$baseline$;
CREATE TEMP TABLE dol_existing ON COMMIT DROP AS
SELECT capture_id,source_profile,source_url,retrieved_at,recorded_at,body_sha256,
       octet_length(body) AS bytes
FROM {TABLE};
"""


def staged_values(captures, retrieved):
    if len(captures) != 2 or len(retrieved) != 2:
        raise ValueError("DOL_HISTORY_CAPTURE_COUNT")
    originals, facts = [], []
    for (raw, evidence), stamp, expected in zip(captures, retrieved, CAPTURES, strict=True):
        report, url, size, digest, rows_digest = expected
        if (
            evidence["source_url"] != url
            or evidence["release_date"] != report[0].isoformat()
            or len(raw) != size
            or sha256(raw) != digest
            or len(evidence["rows"]) != 54
            or row_digest(evidence["rows"]) != rows_digest
            or evidence["point_in_time_certified"] is not False
            or evidence["canonical_ingest_authorized"] is not False
        ):
            raise ValueError("DOL_HISTORY_REPLAY_EVIDENCE")
        dt = datetime.fromisoformat(stamp)
        if dt.tzinfo is None or dt.date() < report[0]:
            raise ValueError("DOL_HISTORY_RETRIEVAL_TIME")
        stamp = dt.astimezone(timezone.utc).isoformat()
        originals.append(
            f"('{url}','{digest}',{size},'{stamp}'::timestamptz,decode('{raw.hex()}','hex'))"
        )
        for row in evidence["rows"]:
            facts.append(f"('{digest}',DATE '{row['date']}',{row['value']},DATE '{report[0]}')")
    return ",\n".join(originals), ",\n".join(facts)


def stage(captures, retrieved):
    originals, facts = staged_values(captures, retrieved)
    return f"""CREATE TEMP TABLE dol_original(
    url text,sha text PRIMARY KEY,bytes integer,retrieved_at timestamptz,body bytea
) ON COMMIT DROP;
INSERT INTO dol_original VALUES
{originals};
CREATE TEMP TABLE dol_facts(
    sha text,day date,value integer,release_date date,PRIMARY KEY(sha,day)
) ON COMMIT DROP;
INSERT INTO dol_facts VALUES
{facts};
"""


def append_history():
    return f"""INSERT INTO {TABLE}(source_profile,source_url,retrieved_at,media_type,parser_version,body)
SELECT '{PROFILE}',url,retrieved_at,'application/pdf','1.0.0',body FROM dol_original
ON CONFLICT(source_profile,body_sha256) DO NOTHING;
INSERT INTO {SILVER}(capture_id,observation_date,observed_value,release_date,published_at,parser_commit)
SELECT b.capture_id,f.day,f.value,f.release_date,
       (f.release_date+time '08:30') AT TIME ZONE 'America/New_York','{PARSER}'
FROM dol_facts f JOIN {TABLE} b
  ON b.source_profile='{PROFILE}' AND b.body_sha256=f.sha
ON CONFLICT(capture_id,observation_date) DO NOTHING;
"""


def verify_history():
    return f"""DO $verify$
BEGIN
    IF (SELECT count(*) FROM {TABLE} WHERE source_profile='{PROFILE}')<>2
       OR EXISTS (SELECT 1 FROM dol_original e WHERE NOT EXISTS (
          SELECT 1 FROM {TABLE} b WHERE b.source_profile='{PROFILE}'
          AND b.body_sha256=e.sha AND b.source_url=e.url AND b.retrieved_at=e.retrieved_at
          AND octet_length(b.body)=e.bytes AND b.body=e.body))
       OR (SELECT count(*) FROM {SILVER})<>108
       OR (SELECT count(DISTINCT observation_date) FROM {SILVER}
          WHERE observation_date BETWEEN DATE '2024-12-14' AND DATE '2026-11-28')<>103
       OR EXISTS (SELECT 1 FROM dol_facts f WHERE NOT EXISTS (
          SELECT 1 FROM {SILVER} s JOIN {TABLE} b USING(capture_id)
          WHERE b.source_profile='{PROFILE}' AND b.body_sha256=f.sha
          AND s.observation_date=f.day AND s.observed_value=f.value
          AND s.release_date=f.release_date AND NOT s.point_in_time_certified
          AND NOT s.canonical_ingest_authorized))
       OR EXISTS (SELECT * FROM dol_existing EXCEPT
          SELECT capture_id,source_profile,source_url,retrieved_at,recorded_at,
                 body_sha256,octet_length(body) FROM {TABLE})
       OR (SELECT count(*) FROM {TABLE})<>(SELECT count(*)+2 FROM dol_existing)
       OR NOT (SELECT relrowsecurity FROM pg_class WHERE oid='{SILVER}'::regclass)
       OR EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
          AND (has_table_privilege(oid,'{SILVER}','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
            OR has_any_column_privilege(oid,'{SILVER}','SELECT,INSERT,UPDATE,REFERENCES')))
    THEN RAISE EXCEPTION 'DOL_HISTORY_PACKAGE_PARITY'; END IF;
END;
$verify$;
"""


def build_candidate(base, captures, retrieved, fingerprint, tick_digest, target="TEST"):
    """Build rollback-first rehearsal only; no production executor or CD admission."""
    if target != "TEST":
        raise ValueError("DOL_HISTORY_NOT_ADMITTED")
    append = append_history()
    verify = verify_history()
    return (
        "BEGIN;\n"
        + guard(fingerprint, tick_digest, target, scope_version(base))
        + extend_scope(base)
        + SCHEMA
        + stage(captures, retrieved)
        + append
        + verify
        + append
        + verify
        + "ROLLBACK;\n"
    )
