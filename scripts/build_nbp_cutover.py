"""Build the scoped NBP cutover candidate from immutable committed SQL.

The candidate is not release authorization. No network or database access here.
"""

import argparse
import io
import json
import zipfile
from pathlib import Path

from scripts.release_evidence import SHA, digest, read_commit_file

ATOMS = (
    "transport_status_v1",
    "dispatch_status_v1",
    "capture_hash_v1",
    "capture_evidence_v1",
)
FIXTURES = ("adapter", "authority", "completion", "finalize", "smoke", "worker")
SOURCES = tuple(f"business-radar/bronze/nbp/{name}.sql" for name in ATOMS) + tuple(
    f"tests/fixtures/nbp_{name}_candidate.sql" for name in FIXTURES
)
LEGACY = "radar_runtime.nbp_tick_v1(boolean)"
BACKUP = "radar_runtime.nbp_tick_legacy_v1(boolean)"
WRAPPER_BODY = (
    "\n    SELECT investment_os_internal.br_bronze_nbp_worker_tick_v1(clock_timestamp(), p_smoke)\n"
)
HEADER = """BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
SET LOCAL search_path = pg_catalog;
SELECT set_config('br.release.legacy_md5', :'legacy_md5', TRUE);
"""
PREFLIGHT = """
DO $guard$
DECLARE
    v_worker oid := to_regprocedure('radar_runtime.nbp_tick_v1(boolean)');
BEGIN
    IF current_setting('br.release.legacy_md5') !~ '^[0-9a-f]{32}$'
        OR v_worker IS NULL
        OR to_regprocedure('radar_runtime.nbp_tick_legacy_v1(boolean)') IS NOT NULL
        OR md5(pg_get_functiondef(v_worker)) <> current_setting('br.release.legacy_md5')
        OR NOT EXISTS (
            SELECT 1 FROM pg_proc WHERE oid = v_worker
                AND proowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)
                AND NOT prosecdef AND prorettype = 'jsonb'::regtype
        ) THEN
        RAISE EXCEPTION 'NBP_LEGACY_DRIFT';
    END IF;
    IF NOT pg_try_advisory_xact_lock(hashtextextended('radar_runtime.nbp_tick_v1', 0)) THEN
        RAISE EXCEPTION 'NBP_BUSY';
    END IF;
    IF EXISTS (SELECT 1 FROM pg_depend WHERE refclassid = 'pg_proc'::regclass
        AND refobjid = v_worker) THEN
        RAISE EXCEPTION 'NBP_LEGACY_DEPENDENTS';
    END IF;
    IF EXISTS (SELECT 1 FROM radar_runtime.nbp_fetch_log WHERE status = 'REQUESTED'
        OR (mode = 'DUE' AND archived_at IS NULL)) THEN
        RAISE EXCEPTION 'NBP_PENDING_WORK';
    END IF;
    IF (SELECT count(*) FROM cron.job WHERE active
        AND command LIKE '%radar_runtime.nbp_tick_v1%') <> 1
        OR NOT EXISTS (SELECT 1 FROM cron.job WHERE active
            AND command = 'select radar_runtime.nbp_tick_v1(false);'
            AND username = current_user AND database = current_database()) THEN
        RAISE EXCEPTION 'NBP_SCHEDULER_DRIFT';
    END IF;
    IF EXISTS (SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'investment_os_internal' AND p.proname LIKE 'br_bronze_nbp_%') THEN
        RAISE EXCEPTION 'NBP_ALREADY_INSTALLED';
    END IF;
    IF to_regprocedure('public.decision_radar_record_global_run_v1(text,timestamptz)') IS NULL
        OR to_regprocedure('public.decision_radar_business_snapshot_v1(timestamptz)') IS NULL
        OR to_regprocedure('public.decision_radar_global_metrics_v1(timestamptz)') IS NULL
        OR to_regprocedure('public.decision_radar_record_occurrence_attempt_v1(bigint,text,uuid,text)') IS NULL
        OR to_regprocedure('public.decision_radar_ingest_qualified_global_v1(text,text,jsonb)') IS NULL
        OR to_regprocedure('public.decision_radar_record_due_failure_v1(text,bigint[],text,text,text)') IS NULL
        OR to_regprocedure('public.decision_radar_occurrence_queue_v1(timestamptz)') IS NULL
        OR to_regprocedure('radar_runtime.parse_nbp_usd_v1(text,text)') IS NULL
        OR to_regprocedure('net.http_get(text,jsonb,jsonb,integer)') IS NULL
        OR to_regclass('net._http_response') IS NULL THEN
        RAISE EXCEPTION 'NBP_DEPENDENCY_MISSING';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.market_source_candidates
        WHERE indicator_code = 'DR_RAW_NBP_USDPLN_MID'
            AND provider = 'NBP official Table A HTML manual'
            AND automation_status = 'APPROVED' AND access_cost_pln = 0
            AND restriction_note LIKE '%NBP_AUTO_DUAL_V1%') THEN
        RAISE EXCEPTION 'NBP_SOURCE_NOT_APPROVED';
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
        AND has_function_privilege(oid, v_worker, 'EXECUTE')) THEN
        RAISE EXCEPTION 'NBP_LEGACY_ACL';
    END IF;
END
$guard$;
"""
SWITCH = f"""
ALTER FUNCTION {LEGACY} RENAME TO nbp_tick_legacy_v1;
CREATE FUNCTION radar_runtime.nbp_tick_v1(p_smoke boolean DEFAULT FALSE)
RETURNS jsonb LANGUAGE sql VOLATILE SECURITY INVOKER
SET search_path = pg_catalog
AS $wrapper${WRAPPER_BODY}$wrapper$;
REVOKE ALL ON FUNCTION {LEGACY} FROM PUBLIC, anon, authenticated, service_role;
DO $guard$
BEGIN
    IF (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE n.nspname='investment_os_internal' AND p.proname LIKE 'br_bronze_nbp_%') <> 10
        OR EXISTS (
            SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
            CROSS JOIN pg_roles r
            WHERE (n.nspname='investment_os_internal' AND p.proname LIKE 'br_bronze_nbp_%'
                OR n.nspname='radar_runtime' AND p.proname IN ('nbp_tick_v1','nbp_tick_legacy_v1'))
                AND r.rolname IN ('anon','authenticated','service_role')
                AND (p.prosecdef OR has_function_privilege(r.oid,p.oid,'EXECUTE'))
        ) THEN
        RAISE EXCEPTION 'NBP_CUTOVER_ACL_OR_COUNT';
    END IF;
END
$guard$;
COMMIT;
"""
ROLLBACK = (
    HEADER
    + f"""
DO $guard$
DECLARE
    v_backup oid := to_regprocedure('{BACKUP}');
    v_current oid := to_regprocedure('{LEGACY}');
BEGIN
    IF NOT pg_try_advisory_xact_lock(hashtextextended('radar_runtime.nbp_tick_v1', 0)) THEN
        RAISE EXCEPTION 'NBP_BUSY';
    END IF;
    IF v_backup IS NULL OR v_current IS NULL
        OR current_setting('br.release.legacy_md5') !~ '^[0-9a-f]{{32}}$'
        OR md5(replace(pg_get_functiondef(v_backup),
            'FUNCTION radar_runtime.nbp_tick_legacy_v1(', 'FUNCTION radar_runtime.nbp_tick_v1('))
            <> current_setting('br.release.legacy_md5')
        OR NOT EXISTS (SELECT 1 FROM pg_proc WHERE oid = v_current AND NOT prosecdef
            AND prosrc = $body${WRAPPER_BODY}$body$)
        OR EXISTS (SELECT 1 FROM pg_depend WHERE refclassid='pg_proc'::regclass
            AND refobjid=v_current) THEN
        RAISE EXCEPTION 'NBP_ROLLBACK_DRIFT';
    END IF;
END
$guard$;
DROP FUNCTION {LEGACY} RESTRICT;
ALTER FUNCTION {BACKUP} RENAME TO nbp_tick_v1;
COMMIT;
"""
)


def make_candidate(commit, read_file=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid candidate commit")
    source = {path: read_file(commit, path) for path in SOURCES}
    if any(not body or len(body) > 65536 for body in source.values()):
        raise ValueError("Invalid NBP source artifact")
    forward = (HEADER + PREFLIGHT).encode() + b"\n".join(source.values()) + SWITCH.encode()
    rollback = ROLLBACK.encode()
    manifest = {
        "scope": "NBP_CUTOVER_CANDIDATE_NOT_AUTHORIZED",
        "commit": commit,
        "sources": {path: digest(body) for path, body in source.items()},
        "files": {"forward.sql": digest(forward), "rollback.sql": digest(rollback)},
    }
    content = {
        "manifest.json": (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode(),
        "forward.sql": forward,
        "rollback.sql": rollback,
    }
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as archive:
        for path, body in sorted(content.items()):
            info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, body)
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    candidate = make_candidate(args.commit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(candidate)
    print(f"NBP cutover CANDIDATE (not authorized): SHA256 {digest(candidate)}")


if __name__ == "__main__":
    main()
