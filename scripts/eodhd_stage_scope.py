"""TEST-only additive Bronze scope rehearsal, preserving the existing predicate."""

from scripts.eodhd_stage_release import SHA, digest, read_commit_file

SOURCE = "business-radar/bronze/shared/capture_schema_v8.sql"
SOURCE_SHA = "88f12068ebb67f2c6eec1f04494e2fa1a1e7f2e631ea6e5ba36549e4bc575d84"
TABLE = "investment_os_internal.br_bronze_capture_v1"
CONSTRAINT = "capture_source_scope"
EXPRESSION = f"""SELECT pg_get_expr(conbin,conrelid)
 FROM pg_constraint WHERE conrelid='{TABLE}'::regclass
 AND conname='{CONSTRAINT}' AND contype='c' AND convalidated"""
BOUNDARY = "\n        OR (\n            source_profile = 'EODHD_CURRENT_EOD_V1'"


def eodhd_predicate(commit, read=read_commit_file):
    """Extract only the final, pinned v8 EODHD disjunct, never the cumulative schema."""
    if not SHA.fullmatch(commit):
        raise ValueError("Full immutable Git commit required")
    raw = read(commit, SOURCE)
    if digest(raw) != SOURCE_SHA:
        raise ValueError("EODHD scope source drift")
    text = raw.decode("utf-8")
    if text.count(BOUNDARY) != 1 or not text.endswith("\n    );\n"):
        raise ValueError("EODHD scope boundary drift")
    return "(source_profile = 'EODHD_CURRENT_EOD_V1'" + text.split(BOUNDARY, 1)[1].removesuffix(
        "\n    );\n"
    )


def union_block(commit, baseline_sha256, read=read_commit_file):
    """Return one bounded DDL block for the synthetic rollback rehearsal.

    The caller must pin the exact existing predicate from its qualified baseline.
    The existing predicate is obtained inside the lock from the trusted catalog.
    """
    if len(baseline_sha256) != 64 or any(c not in "0123456789abcdef" for c in baseline_sha256):
        raise ValueError("Exact baseline predicate SHA256 required")
    predicate = eodhd_predicate(commit, read)
    return f"""LOCK TABLE {TABLE} IN ACCESS EXCLUSIVE MODE;
DO $p01_scope_union$
DECLARE prior text;
BEGIN
    SELECT ({EXPRESSION}) INTO STRICT prior;
    IF prior IS NULL OR encode(sha256(convert_to(prior,'UTF8')),'hex') <> '{baseline_sha256}'
       OR position('SEC_DAILY_INDEX_TEXT_V1' in prior)=0
       OR position('EODHD_CURRENT_EOD_V1' in prior)>0 THEN
        RAISE EXCEPTION 'P01_SCOPE_BASELINE_DRIFT';
    END IF;
    EXECUTE format('ALTER TABLE {TABLE} DROP CONSTRAINT {CONSTRAINT}, '
        'ADD CONSTRAINT {CONSTRAINT} CHECK ((%s) OR (%s))',
        prior, $p01_exact_eodhd$ {predicate} $p01_exact_eodhd$);
END
$p01_scope_union$;
"""


def prepare_union_rehearsal(commit, baseline_sha256, read=read_commit_file):
    """No connection or commit path; output is rollback-only."""
    return (
        "BEGIN;\nSET LOCAL lock_timeout='3s';\nSET LOCAL statement_timeout='30s';\n"
        + union_block(commit, baseline_sha256, read)
        + "ROLLBACK;\n"
    )
