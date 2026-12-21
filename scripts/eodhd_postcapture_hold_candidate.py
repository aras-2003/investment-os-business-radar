"""TEST-only generator for an EODHD post-capture safe hold.

This does not re-enable legacy EODHD. Production use requires an admitted,
protected corrective release and exact private target evidence.
"""

import re

from scripts.eodhd_all_atomic_cutover_candidate import (
    GENERIC_ACL,
    LEGACY,
    TICK,
    TICK_SHA,
    TICKERS,
    attributes,
    function_body,
    sql_digest,
)
from scripts.eodhd_all_cutover_candidate import legacy_successor, tick_successor
from scripts.eodhd_runtime_bridge import CRON, _block
from scripts.release_evidence import digest

HEX = re.compile(r"[0-9a-f]{64}")
WAKE_NAMES = ",".join(f"'br_control_eodhd_wake_{t.lower()}_v1'" for t in TICKERS)
ROUTE_NAMES = ",".join(f"'br_control_eodhd_route_{t.lower()}_v1'" for t in TICKERS)
WAKE_FINGERPRINT = f"""SELECT encode(sha256(convert_to(jsonb_agg(
 jsonb_build_array(name,decrypted_secret) ORDER BY name)::text,'UTF8')),'hex')
 FROM vault.decrypted_secrets WHERE name IN ({WAKE_NAMES})"""


def make_hold(*, previous_tick, legacy_def, tick, cron, wake):
    """Return a non-committing hold transaction; never delete capture history."""
    if digest(previous_tick.encode()) != TICK_SHA:
        raise ValueError("Unqualified tick predecessor")
    if not HEX.fullmatch(cron) or not HEX.fullmatch(wake):
        raise ValueError("Exact cron and wake fingerprints required")
    legacy_pin = digest(legacy_successor(legacy_def).encode())
    tick_pin = digest(function_body(tick_successor(tick)).encode())
    quiet = """IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
 WHERE state='REQUESTED')
 OR EXISTS (SELECT 1 FROM radar_runtime.eodhd_etf_refresh_log_v1 WHERE status='REQUESTED')
 OR EXISTS (SELECT 1 FROM investment_os_internal.eodhd_capture_transport_tickets_v1
 WHERE expires_at>clock_timestamp())
 THEN RAISE EXCEPTION 'P01_HOLD_IN_FLIGHT'; END IF;
 IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1 x
 LEFT JOIN investment_os_internal.br_eodhd_current_result_v1 r USING(execution_id)
 WHERE x.process_id LIKE 'B.EODHD.%'
 AND (x.state='FAILED' OR (x.state='SUCCEEDED' AND r.execution_id IS NULL)))
 THEN RAISE EXCEPTION 'P01_HOLD_UNRESOLVED_HISTORY'; END IF;"""
    expected = f"""IF ({CRON}) IS DISTINCT FROM '{cron}'
 OR ({WAKE_FINGERPRINT}) IS DISTINCT FROM '{wake}'
 OR (SELECT count(*) FROM vault.secrets WHERE name IN ({WAKE_NAMES}))<>8
 OR (SELECT count(*) FROM vault.secrets WHERE name IN ({ROUTE_NAMES}))<>8
 OR {sql_digest(LEGACY)} IS DISTINCT FROM '{legacy_pin}'
 OR (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex') FROM pg_proc
 WHERE oid='{TICK}'::regprocedure) IS DISTINCT FROM '{tick_pin}'
 THEN RAISE EXCEPTION 'P01_HOLD_BASELINE'; END IF;"""
    lock = _block("""IF NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
 OR NOT pg_try_advisory_xact_lock(hashtextextended('radar_runtime.eodhd_etf_refresh_tick_v1',0))
 THEN RAISE EXCEPTION 'P01_HOLD_BUSY'; END IF;""")
    verify = f"""IF ({CRON}) IS DISTINCT FROM '{cron}'
 OR {sql_digest(TICK)} IS DISTINCT FROM '{TICK_SHA}'
 OR {sql_digest(LEGACY)} IS DISTINCT FROM '{legacy_pin}'
 OR EXISTS (SELECT 1 FROM vault.secrets WHERE name IN ({WAKE_NAMES}))
 OR (SELECT count(*) FROM vault.secrets WHERE name IN ({ROUTE_NAMES}))<>8
 OR ({attributes(TICK)}) IS DISTINCT FROM current_setting('br.p01.hold_tick_attributes')
 THEN RAISE EXCEPTION 'P01_HOLD_VERIFY'; END IF;"""
    return (
        "BEGIN;\nSET LOCAL lock_timeout='3s';\nSET LOCAL statement_timeout='30s';\n"
        + lock
        + "LOCK TABLE investment_os_internal.br_control_execution_v1, "
        + "investment_os_internal.eodhd_capture_transport_tickets_v1, "
        + "radar_runtime.eodhd_etf_refresh_log_v1, vault.secrets "
        + "IN SHARE ROW EXCLUSIVE MODE;\n"
        + _block(quiet + GENERIC_ACL + expected)
        + f"SELECT length(set_config('br.p01.hold_tick_attributes',({attributes(TICK)}),true));\n"
        + previous_tick.rstrip()
        + ";\n"
        + f"DELETE FROM vault.secrets WHERE name IN ({WAKE_NAMES});\n"
        + _block(quiet + GENERIC_ACL + verify)
    )
