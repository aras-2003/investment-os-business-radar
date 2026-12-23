"""Contain eight EODHD routes without modifying capture or execution history."""

import re

from scripts.eodhd_all_atomic_cutover_candidate import (
    GENERIC_ACL,
    LEGACY,
    TICK,
    attributes,
    function_body,
    sql_digest,
)
from scripts.eodhd_all_cutover_candidate import legacy_successor, tick_successor
from scripts.eodhd_postcapture_hold_candidate import ROUTE_NAMES, WAKE_FINGERPRINT, WAKE_NAMES
from scripts.eodhd_runtime_bridge import CRON, _block
from scripts.release_evidence import digest

HEX = re.compile(r"[0-9a-f]{64}")
CLAIM = "investment_os_internal.br_eodhd_claim_and_reserve_v1(uuid,text)"
CLAIM_SHA = "5418d4d0a2a6929781a08af0eca6271b2bdad27d40128b7dedaa081be931cd99"
ROUTE_FINGERPRINT = f"""SELECT encode(sha256(convert_to(jsonb_agg(
 jsonb_build_array(name,decrypted_secret) ORDER BY name)::text,'UTF8')),'hex')
 FROM vault.decrypted_secrets WHERE name IN ({ROUTE_NAMES})"""
STOP_CLAIM = """CREATE OR REPLACE FUNCTION investment_os_internal.br_eodhd_claim_and_reserve_v1(
    p_execution_id uuid,p_token text)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
BEGIN
    RETURN jsonb_build_object('allowed',false,'reason','P01_EMERGENCY_STOP');
END;
$function$;
"""


def make_emergency_stop(*, legacy_def, tick, cron, wake, route):
    """Stop dispatch and new claims, retain the shared tick for in-flight reconciliation."""
    if not all(HEX.fullmatch(v) for v in (cron, wake, route)):
        raise ValueError("Exact emergency fingerprints required")
    legacy_pin = digest(legacy_successor(legacy_def).encode())
    tick_pin = digest(function_body(tick_successor(tick)).encode())
    invariant = f"""IF ({CRON}) IS DISTINCT FROM '{cron}'
 OR ({ROUTE_FINGERPRINT}) IS DISTINCT FROM '{route}'
 OR (SELECT count(*) FROM vault.secrets WHERE name IN ({ROUTE_NAMES}))<>8
 OR {sql_digest(LEGACY)} IS DISTINCT FROM '{legacy_pin}'
 OR (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex') FROM pg_proc
 WHERE oid='{TICK}'::regprocedure) IS DISTINCT FROM '{tick_pin}'
 THEN RAISE EXCEPTION 'P01_STOP_BASELINE'; END IF;"""
    before = f"""IF ({WAKE_FINGERPRINT}) IS DISTINCT FROM '{wake}'
 OR (SELECT count(*) FROM vault.secrets WHERE name IN ({WAKE_NAMES}))<>8
 OR {sql_digest(CLAIM)} IS DISTINCT FROM '{CLAIM_SHA}'
 THEN RAISE EXCEPTION 'P01_STOP_CLAIM_OR_WAKE_DRIFT'; END IF;"""
    after = f"""IF EXISTS (SELECT 1 FROM vault.secrets WHERE name IN ({WAKE_NAMES}))
 OR ({attributes(CLAIM)}) IS DISTINCT FROM current_setting('br.p01.stop_claim_attributes')
 OR investment_os_internal.br_eodhd_claim_and_reserve_v1(NULL,NULL)
    IS DISTINCT FROM jsonb_build_object('allowed',false,'reason','P01_EMERGENCY_STOP')
 THEN RAISE EXCEPTION 'P01_STOP_VERIFY'; END IF;"""
    lock = _block("""IF NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
 OR NOT pg_try_advisory_xact_lock(hashtextextended('radar_runtime.eodhd_etf_refresh_tick_v1',0))
 THEN RAISE EXCEPTION 'P01_STOP_BUSY'; END IF;""")
    return (
        "BEGIN;\nSET LOCAL lock_timeout='3s';\nSET LOCAL statement_timeout='30s';\n"
        + lock
        + "LOCK TABLE investment_os_internal.br_control_execution_v1, "
        "investment_os_internal.eodhd_capture_transport_tickets_v1, "
        "radar_runtime.eodhd_etf_refresh_log_v1, vault.secrets "
        "IN SHARE ROW EXCLUSIVE MODE;\n"
        + _block(GENERIC_ACL + invariant + before)
        + f"SELECT length(set_config('br.p01.stop_claim_attributes',({attributes(CLAIM)}),true));\n"
        + STOP_CLAIM
        + f"DELETE FROM vault.secrets WHERE name IN ({WAKE_NAMES});\n"
        + _block(GENERIC_ACL + invariant + after)
    )
