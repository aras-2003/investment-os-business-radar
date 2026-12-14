"""Draft activation transaction; no registered package or production executor."""

from scripts import treasury_finalizer_v3_release as v3
from scripts import treasury_silver_release as silver
from scripts.release_evidence import SHA, digest, read_commit_file
from scripts.treasury_tick_activation_candidate import TICK, successor
from scripts.treasury_warsaw_release import function_guard

SIGNATURE = "investment_os_internal.br_control_tick_v1()"
SETUP = v3.SETUP
SCHEDULER = f"""DO $scheduler$
BEGIN
    IF (SELECT count(*) FROM cron.job WHERE jobname='business-radar-control-plane'
        OR command LIKE '%br_control_tick_v1%')<>1
        OR NOT EXISTS (SELECT 1 FROM cron.job WHERE jobname='business-radar-control-plane'
            AND active AND schedule='*/5 * * * *' AND command='SELECT {SIGNATURE};'
            AND username='postgres' AND database='postgres')
    THEN RAISE EXCEPTION 'TREASURY_TICK_SCHEDULER_DRIFT'; END IF;
END;
$scheduler$;
"""
LOCK = """DO $lock$
BEGIN
    IF NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
        OR NOT pg_try_advisory_xact_lock(hashtextextended('B.TREASURY.CAPTURE.001',0))
        OR NOT pg_try_advisory_xact_lock(hashtextextended('B.NBP.CAPTURE.001',0))
        OR NOT pg_try_advisory_xact_lock(hashtextextended('B.BLS.CAPTURE.001',0))
    THEN RAISE EXCEPTION 'TREASURY_TICK_BUSY'; END IF;
END;
$lock$;
"""
QUIET = """DO $quiet$
BEGIN
    IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE state='REQUESTED') OR EXISTS (SELECT 1 FROM net.http_request_queue)
    THEN RAISE EXCEPTION 'TREASURY_TICK_NOT_DRAINED'; END IF;
END;
$quiet$;
"""
ROUTE = """DO $route$
DECLARE
    cfg jsonb;
BEGIN
    SELECT decrypted_secret::jsonb INTO STRICT cfg FROM vault.decrypted_secrets
    WHERE name='br_control_treasury_route_v1';
    IF cfg->>'process_id' IS DISTINCT FROM 'B.TREASURY.CAPTURE.001'
        OR cfg->>'source_profile' IS DISTINCT FROM 'US_TREASURY_STATIC'
        OR cfg->'approved' IS DISTINCT FROM 'true'::jsonb
        OR cfg->'enabled' IS DISTINCT FROM 'true'::jsonb
        OR cfg->>'cadence' IS DISTINCT FROM 'WARSAW_08_20'
    THEN RAISE EXCEPTION 'ROUTE_DRIFT'; END IF;
EXCEPTION WHEN OTHERS THEN
    RAISE EXCEPTION 'TREASURY_TICK_ROUTE_DRIFT';
END;
$route$;
"""
EVENT_GUARD = f"""DO $event$
BEGIN
    IF ({v3.EVENT_CATALOG}) IS DISTINCT FROM current_setting('br.finalizer.event_catalog')
        OR NOT EXISTS (SELECT 1 FROM pg_class WHERE oid='{v3.EVENT}'::regclass
            AND relowner='postgres'::regrole AND relrowsecurity)
    THEN RAISE EXCEPTION 'TREASURY_TICK_EVENT_DRIFT'; END IF;
END;
$event$;
"""


def sources(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Treasury tick commit identity")
    baseline = read(commit, TICK).decode()
    candidate = v3.pinned(commit, "bounded_control_tick_v5", read)
    if candidate != successor(baseline):
        raise ValueError("Treasury tick registered successor drift")
    return baseline, candidate


def common(commit, read):
    return (
        silver.BASE
        + SCHEDULER
        + ROUTE
        + EVENT_GUARD
        + function_guard(v3.sources(commit, read)[1], v3.FINALIZER, "v")
        + function_guard(
            v3.pinned(commit, "bounded_control_finalize_v2", read),
            "investment_os_internal.br_control_finalize_execution_v2(uuid)",
            "v",
        )
        + function_guard(
            v3.pinned(commit, "bounded_bronze_capture_v1", read),
            "investment_os_internal.br_bronze_treasury_capture_snapshot_v1(bytea,text,timestamptz)",
            "v",
        )
    )


def make_forward(commit, read=read_commit_file):
    baseline, candidate = sources(commit, read)
    return (
        "BEGIN;\n"
        + SETUP
        + LOCK
        + QUIET
        + common(commit, read)
        + v3.POST
        + function_guard(baseline, SIGNATURE, "v")
        + candidate
        + function_guard(candidate, SIGNATURE, "v")
        + common(commit, read)
        + QUIET
        + "COMMIT;\n"
    )


def make_reverse(commit, read=read_commit_file):
    """Draft corrective transaction; retain events and all other data."""
    baseline, candidate = sources(commit, read)
    return (
        "BEGIN;\n"
        + SETUP
        + LOCK
        + QUIET
        + common(commit, read)
        + function_guard(candidate, SIGNATURE, "v")
        + baseline
        + function_guard(baseline, SIGNATURE, "v")
        + common(commit, read)
        + QUIET
        + "COMMIT;\n"
    )


def make_readback(commit, read=read_commit_file, *, active=True):
    baseline, candidate = sources(commit, read)
    return (
        "BEGIN READ ONLY;\n"
        + SETUP
        + common(commit, read)
        + function_guard(candidate if active else baseline, SIGNATURE, "v")
        + "ROLLBACK;\n"
    )


def candidate_digest(commit, read=read_commit_file):
    return digest(
        (
            make_forward(commit, read)
            + make_readback(commit, read)
            + make_reverse(commit, read)
            + make_readback(commit, read, active=False)
        ).encode()
    )
