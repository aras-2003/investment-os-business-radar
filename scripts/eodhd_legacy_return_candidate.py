"""TEST-only proposal to return six ETF routes after the P01 safe hold.

CLD and DIG had no automatic legacy route. This is not a release executor.
"""

import re

from scripts.eodhd_all_atomic_cutover_candidate import (
    GENERIC_ACL,
    LEGACY,
    TICK,
    TICK_SHA,
    attributes,
    sql_digest,
)
from scripts.eodhd_all_cutover_candidate import legacy_successor
from scripts.eodhd_postcapture_hold_candidate import ROUTE_NAMES, WAKE_NAMES
from scripts.eodhd_runtime_bridge import CRON, _block
from scripts.release_evidence import digest

HEX = re.compile(r"[0-9a-f]{64}")
PLANNER = "radar_runtime.eodhd_etf_refresh_plan_v1(timestamptz)"


def make_legacy_return(*, legacy_def, cron, planner):
    """Produce a non-committing, fingerprint-bound return to legacy."""
    if not HEX.fullmatch(cron) or not HEX.fullmatch(planner):
        raise ValueError("Exact cron and planner digests required")
    held_legacy = digest(legacy_successor(legacy_def).encode())
    previous_legacy = digest(legacy_def.encode())
    quiet = """IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
 WHERE state='REQUESTED')
 OR EXISTS (SELECT 1 FROM radar_runtime.eodhd_etf_refresh_log_v1 WHERE status='REQUESTED')
 OR EXISTS (SELECT 1 FROM investment_os_internal.eodhd_capture_transport_tickets_v1
 WHERE expires_at>clock_timestamp())
 THEN RAISE EXCEPTION 'P01_RETURN_IN_FLIGHT'; END IF;
 IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1 x
 LEFT JOIN investment_os_internal.br_eodhd_current_result_v1 r USING(execution_id)
 WHERE x.process_id LIKE 'B.EODHD.%'
 AND (x.state='FAILED' OR (x.state='SUCCEEDED' AND r.execution_id IS NULL)))
 THEN RAISE EXCEPTION 'P01_RETURN_UNRESOLVED'; END IF;"""
    precondition = f"""IF ({CRON}) IS DISTINCT FROM '{cron}'
 OR {sql_digest(TICK)} IS DISTINCT FROM '{TICK_SHA}'
 OR {sql_digest(LEGACY)} IS DISTINCT FROM '{held_legacy}'
 OR {sql_digest(PLANNER)} IS DISTINCT FROM '{planner}'
 OR EXISTS (SELECT 1 FROM vault.secrets WHERE name IN ({WAKE_NAMES}))
 OR (SELECT count(*) FROM vault.secrets WHERE name IN ({ROUTE_NAMES}))<>8
 THEN RAISE EXCEPTION 'P01_RETURN_BASELINE'; END IF;"""
    planner_check = """DECLARE plan jsonb; BEGIN
 plan:=radar_runtime.eodhd_etf_refresh_plan_v1(statement_timestamp());
 IF plan->>'status' IS DISTINCT FROM 'PLAN_READY'
 OR jsonb_typeof(plan->'rows') IS DISTINCT FROM 'array'
 OR jsonb_array_length(plan->'rows')<>6
 OR (SELECT count(DISTINCT r->>'ticker') FROM jsonb_array_elements(plan->'rows') r
     WHERE r->>'ticker'=ANY(ARRAY['IUIT','XDWT','SWDA','SMH','EMIM','WSML'])
       AND r->>'state'='CURRENT')<>6
 THEN RAISE EXCEPTION 'P01_RETURN_LEGACY_NOT_CURRENT'; END IF;
 END;"""
    lock = _block("""IF NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
 OR NOT pg_try_advisory_xact_lock(hashtextextended('radar_runtime.eodhd_etf_refresh_tick_v1',0))
 THEN RAISE EXCEPTION 'P01_RETURN_BUSY'; END IF;""")
    verify = f"""IF ({CRON}) IS DISTINCT FROM '{cron}'
 OR {sql_digest(TICK)} IS DISTINCT FROM '{TICK_SHA}'
 OR {sql_digest(LEGACY)} IS DISTINCT FROM '{previous_legacy}'
 OR {sql_digest(PLANNER)} IS DISTINCT FROM '{planner}'
 OR EXISTS (SELECT 1 FROM vault.secrets WHERE name IN ({WAKE_NAMES}))
 OR (SELECT count(*) FROM vault.secrets WHERE name IN ({ROUTE_NAMES}))<>8
 OR ({attributes(LEGACY)}) IS DISTINCT FROM current_setting('br.p01.return_legacy_attributes')
 THEN RAISE EXCEPTION 'P01_RETURN_VERIFY'; END IF;"""
    return (
        "BEGIN;\nSET LOCAL lock_timeout='3s';\nSET LOCAL statement_timeout='30s';\n"
        + lock
        + "LOCK TABLE investment_os_internal.br_control_execution_v1, "
        + "investment_os_internal.eodhd_capture_transport_tickets_v1, "
        + "radar_runtime.eodhd_etf_refresh_log_v1, vault.secrets "
        + "IN SHARE ROW EXCLUSIVE MODE;\n"
        + "LOCK TABLE public.instruments, public.position_snapshots, public.portfolio_snapshots, "
        + "public.market_source_candidates, public.market_indicators, "
        + "public.decision_radar_scoped_raw_facts, investment_os_internal.eodhd_series_gate, "
        + "investment_os_internal.eodhd_quality_exceptions, "
        + "investment_os_internal.eodhd_vintage_receipts IN SHARE MODE;\n"
        + _block(quiet + GENERIC_ACL + precondition)
        + "DO $planner$ "
        + planner_check
        + " $planner$;\n"
        + f"SELECT length(set_config('br.p01.return_legacy_attributes',({attributes(LEGACY)}),true));\n"
        + legacy_def.rstrip()
        + ";\n"
        + _block(quiet + GENERIC_ACL + verify)
        + "DO $planner$ "
        + planner_check
        + " $planner$;\n"
    )
