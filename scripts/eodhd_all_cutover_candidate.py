"""Generate bounded eight-route TEST candidates from already qualified SQL."""

from scripts.eodhd_iuit_cutover_candidate import LEGACY_ANCHOR, LEGACY_SHA, replace_unique
from scripts.release_evidence import digest

TICKERS = ("IUIT", "XDWT", "SWDA", "SMH", "EMIM", "WSML", "CLD", "DIG")
PROCESSES = tuple(f"B.EODHD.{ticker}.001" for ticker in TICKERS)
PROCESS_ARRAY = "ARRAY[" + ",".join(f"'{p}'" for p in PROCESSES) + "]"
TICKER_LIST = ",".join(f"'{ticker}'" for ticker in TICKERS)
SCOPE_GUARD = (
    f"    IF p_process_id IS NULL OR NOT p_process_id=ANY({PROCESS_ARRAY}) THEN\n"
    "        RETURN jsonb_build_object('status','BLOCKED_AUTHORIZATION'); END IF;\n"
)
PINS = {
    "eodhd_plan_iuit_slot_v1": "1c4188c3ed5dbd0e1e9ea896c0593caaebded8da429cf80471ad8754e7cede8d",
    "eodhd_dispatch_iuit_v1": "fc4d91d70d0da77db152ba9cfccb9b68327848369d4c6e208b3fff0a8e225baf",
    "eodhd_reconcile_iuit_v1": "d2b05f30ab5e7482c335add41b28c0c7f2b0f908d045300d9f2fda8222a7e642",
    "tick_v6": "3e4b6f8e668c56b90523e93bcce734a33a73f404daae5e339a68ae474c7e2adc",
}


def pinned(sql, name):
    if digest(sql.encode()) != PINS[name]:
        raise ValueError(f"Unqualified source: {name}")
    return sql


def legacy_successor(definition):
    if digest(definition.encode()) != LEGACY_SHA:
        raise ValueError("Legacy production definition drift")
    predicate = LEGACY_ANCHOR + f" and coalesce(x->>'ticker','') NOT IN ({TICKER_LIST})"
    return replace_unique(definition, LEGACY_ANCHOR, predicate)


def generic(sql, old, new, name):
    sql = pinned(sql, name)
    sql = replace_unique(sql, old + "(p_time", new + "(p_process_id text,p_time")
    sql = replace_unique(sql, old + "(timestamptz)", new + "(text,timestamptz)")
    return replace_unique(sql, "\nBEGIN\n", "\nBEGIN\n" + SCOPE_GUARD)


def plan_successor(sql):
    sql = generic(
        sql, "br_eodhd_plan_iuit_slot_v1", "br_eodhd_plan_slot_v2", "eodhd_plan_iuit_slot_v1"
    )
    if sql.count("process_id='B.EODHD.IUIT.001'") != 2:
        raise ValueError("Plan process anchor drift")
    sql = sql.replace("process_id='B.EODHD.IUIT.001'", "process_id=p_process_id")
    anchor = "    IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1"
    guard = """    IF EXISTS (
        SELECT 1 FROM investment_os_internal.eodhd_capture_transport_tickets_v1
        WHERE ticker=split_part(p_process_id,'.',3)
          AND (issued_at AT TIME ZONE 'UTC')::date=(p_time AT TIME ZONE 'UTC')::date
    ) THEN RETURN jsonb_build_object('status','SLOT_USED'); END IF;
"""
    # Two execution checks follow. Insert before the first, not the second.
    if sql.count(anchor) != 2:
        raise ValueError("Plan guard anchor drift")
    return sql.replace(anchor, guard + anchor, 1)


def dispatch_successor(sql):
    sql = generic(
        sql, "br_eodhd_dispatch_iuit_v1", "br_eodhd_dispatch_v2", "eodhd_dispatch_iuit_v1"
    )
    sql = replace_unique(sql, "'B.EODHD.IUIT.001';", "p_process_id;")
    sql = replace_unique(
        sql,
        "'br_control_eodhd_wake_iuit_v1'",
        "'br_control_eodhd_wake_'||lower(split_part(process_code,'.',3))||'_v1'",
    )
    return replace_unique(
        sql, "br_eodhd_plan_iuit_slot_v1(p_time)", "br_eodhd_plan_slot_v2(process_code,p_time)"
    )


def reconcile_successor(sql):
    sql = generic(
        sql, "br_eodhd_reconcile_iuit_v1", "br_eodhd_reconcile_v2", "eodhd_reconcile_iuit_v1"
    )
    sql = replace_unique(sql, "    e record;", "    e record;\n    route jsonb;")
    # Keep the whitelist constants intact: replace only exact predicate/call sites.
    sql = replace_unique(
        sql, "hashtextextended('B.EODHD.IUIT.001',0)", "hashtextextended(p_process_id,0)"
    )
    sql = replace_unique(sql, "x.process_id='B.EODHD.IUIT.001'", "x.process_id=p_process_id")
    sql = replace_unique(
        sql,
        "        AND (x.slot_at AT TIME ZONE 'UTC')::date=(p_time AT TIME ZONE 'UTC')::date\n",
        "        AND x.slot_at<=p_time\n",
    )
    sql = replace_unique(
        sql,
        "    IF investment_os_internal.br_eodhd_approved_route_v1('B.EODHD.IUIT.001')->'authorized'",
        "    route:=investment_os_internal.br_eodhd_approved_route_v1(p_process_id);\n"
        "    IF route->'authorized'",
    )
    sql = replace_unique(sql, "'IUIT.LSE',e.target", "route->>'symbol',e.target")
    sql = replace_unique(sql, "'DR_SCOPE_ETF_DAILY_CLOSE_RAW',", "route->'codes'->>0,")
    return replace_unique(sql, "'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',", "route->'codes'->>1,")


def tick_successor(sql):
    sql = pinned(sql, "tick_v6")
    sql = replace_unique(
        sql,
        "    iuit constant text := 'B.EODHD.IUIT.001';",
        f"    eodhd_routes constant text[] := {PROCESS_ARRAY};\n    route text;",
    )
    sql = replace_unique(
        sql, "\n       OR NOT pg_try_advisory_xact_lock(hashtextextended(iuit,0))", ""
    )
    sql = replace_unique(
        sql,
        "process_id NOT IN (treasury,nbp,bls,iuit)",
        "NOT process_id=ANY(ARRAY[treasury,nbp,bls]||eodhd_routes)",
    )
    sql = replace_unique(sql, "(process_id=iuit AND", "(process_id=ANY(eodhd_routes) AND")
    sql = replace_unique(sql, "pending.process_id=iuit", "pending.process_id=ANY(eodhd_routes)")
    sql = replace_unique(
        sql,
        "    iuit_result jsonb;",
        "    iuit_result jsonb;\n    eodhd_states jsonb := '{}'::jsonb;",
    )
    sql = replace_unique(
        sql,
        "||jsonb_build_object('process_id',iuit);\n        END IF;\n        RAISE",
        "||jsonb_build_object('process_id',pending.process_id);\n        END IF;\n        RAISE",
    )
    start = sql.index("    iuit_result:=investment_os_internal.br_eodhd_reconcile_iuit_v1")
    end = sql.index("    RETURN jsonb_build_object('status','IDLE','treasury'", start)
    loop = """    FOREACH route IN ARRAY eodhd_routes LOOP
        iuit_result:=investment_os_internal.br_eodhd_reconcile_v2(route,tick_at);
        IF iuit_result->>'status' IS NULL OR
            iuit_result->>'status' NOT IN ('IDLE','BLOCKED_AUTHORIZATION','BLOCKED_SILVER') THEN
            RETURN iuit_result||jsonb_build_object('process_id',route);
        END IF;
        IF iuit_result->>'status' IS DISTINCT FROM 'IDLE' THEN
            eodhd_states:=eodhd_states||jsonb_build_object(route,iuit_result->>'status');
            CONTINUE;
        END IF;
        iuit_result:=investment_os_internal.br_eodhd_dispatch_v2(route,tick_at);
        IF iuit_result->>'status' IS NULL OR
            iuit_result->>'status' NOT IN ('BLOCKED_CONFIGURATION','BLOCKED_AUTHORIZATION',
            'NOT_DUE','SLOT_USED','DAILY_REQUEST_CAP') THEN
            RETURN iuit_result||jsonb_build_object('process_id',route);
        END IF;
        eodhd_states:=eodhd_states||jsonb_build_object(route,iuit_result->>'status');
    END LOOP;
"""
    sql = sql[:start] + loop + sql[end:]
    return replace_unique(
        sql,
        "'iuit',iuit_result->>'status'",
        "'iuit',eodhd_states->>'B.EODHD.IUIT.001','eodhd',eodhd_states",
    )
