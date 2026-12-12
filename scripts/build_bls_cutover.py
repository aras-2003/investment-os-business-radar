"""BLS release candidate from exact Git bytes and a reviewed private baseline.

No network, database access, or release authorization. Generated package is PRIVATE.
"""

import argparse
import io
import json
import os
import re
import zipfile
from pathlib import Path

from scripts.patch_bls_worker import patch_worker
from scripts.release_evidence import SHA, digest, read_commit_file

ATOM = "business-radar/bronze/bls/request_body_v1.sql"
PATCH = "scripts/patch_bls_worker.py"
BUILDER = "scripts/build_bls_cutover.py"
SOURCES = (ATOM, PATCH, BUILDER)
SIGNATURE = "radar_runtime.macro_html_tick_v1()"
HEADER = """BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
SET LOCAL search_path = pg_catalog;
"""
GUARD = """
DO $guard$
DECLARE
    w oid := to_regprocedure('radar_runtime.macro_html_tick_v1()');
BEGIN
    IF w IS NULL OR NOT EXISTS (
        SELECT 1 FROM pg_proc WHERE oid=w AND proowner=(SELECT oid FROM pg_roles WHERE rolname=current_user)
            AND NOT prosecdef AND prorettype='jsonb'::regtype
    ) OR EXISTS (
        SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
            AND has_function_privilege(oid,w,'EXECUTE')
    ) THEN RAISE EXCEPTION 'BLS_WORKER_IDENTITY_OR_ACL'; END IF;
    IF NOT pg_try_advisory_xact_lock(hashtextextended('radar_runtime.macro_html_tick_v1',0))
    THEN RAISE EXCEPTION 'BLS_BUSY'; END IF;
    IF EXISTS (SELECT 1 FROM radar_runtime.macro_html_fetch_log
        WHERE status IN ('REQUESTED','DISCOVERY_REQUESTED') OR (mode='DUE' AND archived_at IS NULL))
    THEN RAISE EXCEPTION 'BLS_PENDING_WORK'; END IF;
    IF (SELECT count(*) FROM cron.job WHERE active
        AND command ILIKE '%radar_runtime.macro_html_tick_v1%') <> 1
        OR NOT EXISTS (SELECT 1 FROM cron.job WHERE active
            AND command='select radar_runtime.macro_html_tick_v1();'
            AND username=current_user AND database=current_database())
    THEN RAISE EXCEPTION 'BLS_SCHEDULER_DRIFT'; END IF;
    IF to_regprocedure('public.decision_radar_record_global_run_v1(text,timestamptz)') IS NULL
        OR to_regprocedure('public.decision_radar_business_snapshot_v1(timestamptz)') IS NULL
        OR to_regprocedure('public.decision_radar_global_metrics_v1(timestamptz)') IS NULL
        OR to_regprocedure('public.decision_radar_record_occurrence_attempt_v1(bigint,text,uuid,text)') IS NULL
        OR to_regprocedure('public.decision_radar_occurrence_queue_v1(timestamptz)') IS NULL
        OR to_regprocedure('public.decision_radar_ingest_macro_v1(text,text,date,text,jsonb)') IS NULL
        OR to_regprocedure('radar_runtime.parse_bls_employment_v1(text,date)') IS NULL
        OR to_regprocedure('net.http_post(text,jsonb,jsonb,jsonb,integer)') IS NULL
        OR to_regclass('net._http_response') IS NULL
    THEN RAISE EXCEPTION 'BLS_DEPENDENCY_MISSING'; END IF;
END
$guard$;
"""
APPROVAL = """
DO $approval$
BEGIN
    IF (SELECT count(DISTINCT c.indicator_code) FROM public.market_source_candidates c
        JOIN public.market_indicators i USING(indicator_code)
        WHERE c.indicator_code IN ('DR_RAW_PAYROLL_LEVEL','DR_RAW_PAYROLL_CHANGE','DR_RAW_UNEMP_RATE')
            AND c.provider='BLS Employment Situation HTML' AND c.automation_status='APPROVED'
            AND c.access_cost_pln=0 AND i.is_enabled AND c.restriction_note LIKE '%BLS_API_V1_AUTO_20261205%') <> 3
    THEN RAISE EXCEPTION 'BLS_SOURCE_NOT_APPROVED'; END IF;
    IF to_regprocedure('investment_os_internal.br_bronze_bls_request_body_v1(date)') IS NOT NULL
    THEN RAISE EXCEPTION 'BLS_ATOM_ALREADY_INSTALLED'; END IF;
END
$approval$;
"""


def assert_definition(expected):
    if not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise ValueError("Invalid definition digest")
    return f"""
DO $definition$
BEGIN
    IF encode(sha256(convert_to(pg_get_functiondef('{SIGNATURE}'::regprocedure),'UTF8')),'hex')
        IS DISTINCT FROM '{expected}'
    THEN RAISE EXCEPTION 'BLS_DEFINITION_DRIFT'; END IF;
END
$definition$;
"""


def make_candidate(commit, baseline, expected_sha256, read_file=read_commit_file):
    if not SHA.fullmatch(commit) or not 0 < len(baseline) <= 65536:
        raise ValueError("Invalid candidate identity or baseline size")
    # Require the exact builder and patch implementation at the requested commit.
    if read_file(commit, PATCH) != Path(__file__).with_name("patch_bls_worker.py").read_bytes():
        raise ValueError("Patch checkout differs from requested commit")
    if read_file(commit, BUILDER) != Path(__file__).read_bytes():
        raise ValueError("Builder checkout differs from requested commit")
    candidate = patch_worker(baseline, expected_sha256)
    atom = read_file(commit, ATOM)
    if not 0 < len(atom) <= 65536:
        raise ValueError("Invalid atom")
    forward = (
        (HEADER + GUARD + assert_definition(expected_sha256) + APPROVAL).encode()
        + atom
        + b"\n"
        + candidate
        + b";\n"
        + (assert_definition(digest(candidate)) + GUARD + "COMMIT;\n").encode()
    )
    rollback = (
        (HEADER + GUARD + assert_definition(digest(candidate))).encode()
        + baseline
        + b";\n"
        + (assert_definition(expected_sha256) + GUARD + "COMMIT;\n").encode()
    )
    content = {"forward.sql": forward, "rollback.sql": rollback}
    manifest = {
        "scope": "PRIVATE_BLS_CUTOVER_CANDIDATE_NOT_AUTHORIZED",
        "commit": commit,
        "sources": {path: digest(read_file(commit, path)) for path in SOURCES},
        "baseline_sha256": expected_sha256,
        "candidate_sha256": digest(candidate),
        "files": {name: digest(raw) for name, raw in content.items()},
    }
    content["manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as archive:
        for path, body in sorted(content.items()):
            info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            archive.writestr(info, body)
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    candidate = make_candidate(args.commit, args.baseline.read_bytes(), args.expected_sha256)
    with os.fdopen(
        os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
    ) as stream:
        stream.write(candidate)
    print("PRIVATE BLS candidate SHA256", digest(candidate), "PROD NOT AUTHORIZED")


if __name__ == "__main__":
    main()
