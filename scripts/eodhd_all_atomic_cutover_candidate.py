"""Non-admitted atomic eight-route cutover rehearsal; no live invocation."""

from dataclasses import dataclass

from scripts.eodhd_all_cutover_candidate import (
    TICKERS,
    dispatch_successor,
    legacy_successor,
    plan_successor,
    reconcile_successor,
    tick_successor,
)
from scripts.eodhd_direct_sql_release import ACL, NEW_FINGERPRINT, baseline_guard
from scripts.eodhd_runtime_bridge import CRON, IDLE, _block
from scripts.release_evidence import digest

TICK_SHA = "5646932c4725c5f6ae874550b4a5f00114dcdb91ea0d7853d4f8d78a9ba708e5"
SYMBOLS = (
    "IUIT.LSE",
    "XDWT.LSE",
    "IWDA.LSE",
    "SMH.LSE",
    "EIMI.LSE",
    "WSML.LSE",
    "CLD.WAR",
    "DIG.WAR",
)
GENERIC = (
    "investment_os_internal.br_eodhd_plan_slot_v2(text,timestamptz)",
    "investment_os_internal.br_eodhd_dispatch_v2(text,timestamptz)",
    "investment_os_internal.br_eodhd_reconcile_v2(text,timestamptz)",
)
LEGACY = "radar_runtime.eodhd_etf_refresh_tick_v1()"
TICK = "investment_os_internal.br_control_tick_v1()"
NAMES = tuple(
    f"br_control_eodhd_{kind}_{ticker.lower()}_v1"
    for ticker in TICKERS
    for kind in ("route", "wake")
)
NAMES_SQL = ",".join(f"'{name}'" for name in NAMES)
SIGNATURES = ",".join(f"('{sig}')" for sig in GENERIC)
QUIET = """IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
 WHERE state='REQUESTED')
 OR EXISTS (SELECT 1 FROM radar_runtime.eodhd_etf_refresh_log_v1 WHERE status='REQUESTED')
 OR EXISTS (SELECT 1 FROM investment_os_internal.eodhd_capture_transport_tickets_v1
 WHERE expires_at>clock_timestamp())
 THEN RAISE EXCEPTION 'P01_CUTOVER_PENDING'; END IF;"""
ABSENT = f"""IF EXISTS (SELECT 1 FROM vault.secrets WHERE name IN ({NAMES_SQL}))
 OR EXISTS (SELECT 1 FROM (VALUES {SIGNATURES}) s(sig)
 WHERE to_regprocedure(s.sig) IS NOT NULL)
 THEN RAISE EXCEPTION 'P01_CUTOVER_ALREADY_PRESENT'; END IF;"""
GENERIC_ACL = f"""IF EXISTS (SELECT 1 FROM (VALUES {SIGNATURES}) s(sig)
 LEFT JOIN pg_proc p ON p.oid=to_regprocedure(s.sig)
 WHERE p.oid IS NULL OR pg_get_userbyid(p.proowner)<>'postgres' OR p.prosecdef
 OR p.proconfig IS DISTINCT FROM ARRAY['search_path=""']::text[]
 OR has_function_privilege('anon',p.oid,'EXECUTE')
 OR has_function_privilege('authenticated',p.oid,'EXECUTE')
 OR has_function_privilege('service_role',p.oid,'EXECUTE'))
 THEN RAISE EXCEPTION 'P01_CUTOVER_GENERIC_ACL'; END IF;"""


@dataclass(frozen=True)
class Cutover:
    forward: str
    inverse: str


def sql_digest(sig):
    return f"encode(sha256(convert_to(pg_get_functiondef('{sig}'::regprocedure),'UTF8')),'hex')"


def attributes(sig):
    return (
        "SELECT encode(sha256(convert_to(jsonb_build_array(pg_get_userbyid(proowner),"
        "proacl::text,prosecdef,proconfig,provolatile,prorettype)::text,'UTF8')),'hex') "
        f"FROM pg_proc WHERE oid='{sig}'::regprocedure"
    )


def function_body(sql):
    if sql.count("$function$") != 2:
        raise ValueError("Unexpected tick source delimiters")
    return sql.split("$function$")[1]


def route_config(input_pin):
    if len(input_pin) != 64 or any(c not in "0123456789abcdef" for c in input_pin):
        raise ValueError("Exact staged input digest required")
    statements = [
        """DO $gateway$
DECLARE token text; url text; payload text; claims jsonb; cfg jsonb; raw text;
 ticker text; evidence text;
BEGIN
 BEGIN
  SELECT CASE WHEN name='br_p01_eodhd_cutover_input_v1' THEN decrypted_secret ELSE NULL END
  INTO STRICT raw FROM vault.decrypted_secrets WHERE name='br_p01_eodhd_cutover_input_v1';
  IF encode(sha256(convert_to(raw,'UTF8')),'hex') IS DISTINCT FROM '__INPUT_DIGEST__'
  THEN RAISE EXCEPTION 'P01_GATEWAY_INPUT_DRIFT'; END IF;
  cfg:=raw::jsonb;
 EXCEPTION WHEN no_data_found OR too_many_rows OR data_exception THEN
  RAISE EXCEPTION 'P01_GATEWAY_INPUT';
 END;
 IF jsonb_typeof(cfg) IS DISTINCT FROM 'object'
 OR cfg - ARRAY['project_url','anon_jwt','retention'] <> '{}'::jsonb
 OR jsonb_typeof(cfg->'retention') IS DISTINCT FROM 'object'
 OR (cfg->'retention') - ARRAY['iuit','xdwt','swda','smh','emim','wsml','cld','dig'] <> '{}'::jsonb
 THEN RAISE EXCEPTION 'P01_GATEWAY_INPUT'; END IF;
 FOREACH ticker IN ARRAY ARRAY['iuit','xdwt','swda','smh','emim','wsml','cld','dig'] LOOP
  evidence:=cfg->'retention'->>ticker;
  IF jsonb_typeof(cfg->'retention'->ticker) IS DISTINCT FROM 'string'
  OR length(btrim(coalesce(evidence,''))) NOT BETWEEN 1 AND 256
  THEN RAISE EXCEPTION 'P01_RETENTION_INPUT'; END IF;
  PERFORM set_config('br.p01.retention_'||ticker,evidence,true);
 END LOOP;
 token:=cfg->>'anon_jwt'; url:=cfg->>'project_url';
 IF url IS DISTINCT FROM 'https://tywxkbbrgjpiqzgzqqoy.supabase.co'
 OR coalesce(token,'') !~ '^[A-Za-z0-9_-]+[.][A-Za-z0-9_-]+[.][A-Za-z0-9_-]+$'
 OR length(token)>2048 THEN RAISE EXCEPTION 'P01_GATEWAY_FORMAT'; END IF;
 BEGIN
  payload:=translate(split_part(token,'.',2),'-_','+/');
  payload:=payload||repeat('=',(4-length(payload)%4)%4);
  claims:=convert_from(decode(payload,'base64'),'UTF8')::jsonb;
 EXCEPTION WHEN data_exception THEN
  RAISE EXCEPTION 'P01_GATEWAY_FORMAT';
 END;
 IF claims->>'role' IS DISTINCT FROM 'anon'
 OR claims->>'ref' IS DISTINCT FROM substring(url FROM 9 FOR 20)
 OR jsonb_typeof(claims->'exp') IS DISTINCT FROM 'number'
 OR (claims->>'exp')::numeric<=extract(epoch FROM clock_timestamp())+120
 THEN RAISE EXCEPTION 'P01_GATEWAY_CLAIMS'; END IF;
 PERFORM set_config('br.p01.project_url',url,true);
 PERFORM set_config('br.p01.anon_jwt',token,true);
END $gateway$;""".replace("__INPUT_DIGEST__", input_pin),
    ]
    for ticker, symbol in zip(TICKERS, SYMBOLS, strict=True):
        tag = ticker.lower()
        process = f"B.EODHD.{ticker}.001"
        currency = "PLN" if symbol.endswith(".WAR") else "USD"
        # The protected input is read only from Vault, never interpolated into SQL.
        statements.append(
            f"""SELECT vault.create_secret(jsonb_build_object(
 'process_id','{process}','ticker','{ticker}','symbol','{symbol}','currency','{currency}',
 'source_profile','EODHD_CURRENT_EOD_V1','receipt_contract','BR_EODHD_CLAIMED_RECEIPT_V1',
 'approved',true,'raw_retention_approved',true,
 'retention_evidence',current_setting('br.p01.retention_{tag}'))::text,'br_control_eodhd_route_{tag}_v1');
SELECT vault.create_secret(jsonb_build_object(
 'process_id','{process}','approved',true,'enabled',true,
 'project_url',current_setting('br.p01.project_url'),'anon_jwt',current_setting('br.p01.anon_jwt'))::text,
 'br_control_eodhd_wake_{tag}_v1');"""
        )
    return "\n".join(statements) + "\n"


def make_candidate(
    *,
    plan,
    dispatch,
    reconcile,
    tick,
    legacy_def,
    previous_tick,
    baseline,
    receipt,
    cron,
    input_pin,
):
    if digest(previous_tick.encode()) != TICK_SHA:
        raise ValueError("Unqualified production tick predecessor")
    for value in (baseline, receipt, cron):
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("Exact baseline, receipt and cron digests required")
    successor = legacy_successor(legacy_def)
    legacy_pin = digest(legacy_def.encode())
    legacy_new = digest(successor.encode())
    locks = (
        "SET LOCAL lock_timeout='3s';\nSET LOCAL statement_timeout='30s';\n"
        + _block("""IF NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
 OR NOT pg_try_advisory_xact_lock(hashtextextended('radar_runtime.eodhd_etf_refresh_tick_v1',0))
 THEN RAISE EXCEPTION 'P01_CUTOVER_BUSY'; END IF;""")
        + "LOCK TABLE investment_os_internal.br_control_execution_v1, "
        "investment_os_internal.eodhd_capture_transport_tickets_v1, "
        "radar_runtime.eodhd_etf_refresh_log_v1, vault.secrets "
        "IN SHARE ROW EXCLUSIVE MODE;\n"
    )
    cron_guard = _block(f"""IF ({CRON}) IS DISTINCT FROM '{cron}'
 THEN RAISE EXCEPTION 'P01_CUTOVER_CRON_DRIFT'; END IF;""")
    exact_before = baseline_guard(baseline) + _block(
        IDLE
        + ACL
        + QUIET
        + ABSENT
        + f"""IF ({NEW_FINGERPRINT}) IS DISTINCT FROM '{receipt}'
 OR {sql_digest(TICK)} IS DISTINCT FROM '{TICK_SHA}'
 OR {sql_digest(LEGACY)} IS DISTINCT FROM '{legacy_pin}'
 THEN RAISE EXCEPTION 'P01_CUTOVER_BASELINE'; END IF;"""
    )
    tick_next = tick_successor(tick)
    tick_body_sha = digest(function_body(tick_next).encode())
    pin_attributes = "".join(
        f"SELECT length(set_config('br.p01.{key}_attributes',({attributes(sig)}),true));\n"
        for key, sig in (("tick", TICK), ("legacy", LEGACY))
    )
    attribute_guard = _block(
        "IF "
        + " OR ".join(
            f"({attributes(sig)}) IS DISTINCT FROM current_setting('br.p01.{key}_attributes')"
            for key, sig in (("tick", TICK), ("legacy", LEGACY))
        )
        + " THEN RAISE EXCEPTION 'P01_CUTOVER_ATTRIBUTE_DRIFT'; END IF;"
    )
    verified = (
        _block(
            GENERIC_ACL
            + f"""IF {sql_digest(LEGACY)} IS DISTINCT FROM '{legacy_new}'
 OR (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex') FROM pg_proc
 WHERE oid='{TICK}'::regprocedure) IS DISTINCT FROM '{tick_body_sha}'
 OR (SELECT count(*)<>16 OR count(DISTINCT name)<>16 FROM vault.secrets WHERE name IN ({NAMES_SQL}))
 OR EXISTS (SELECT 1 FROM unnest(ARRAY[{",".join(f"'B.EODHD.{t}.001'" for t in TICKERS)}]) p
 WHERE investment_os_internal.br_eodhd_approved_route_v1(p)->'authorized' IS DISTINCT FROM 'true'::jsonb)
 THEN RAISE EXCEPTION 'P01_CUTOVER_VERIFY'; END IF;"""
        )
        + attribute_guard
        + cron_guard
    )
    # Deliberately no COMMIT; caller must use an isolated rollback rehearsal.
    forward = (
        "BEGIN;\n"
        + locks
        + cron_guard
        + exact_before
        + pin_attributes
        + plan_successor(plan)
        + "\n"
        + dispatch_successor(dispatch)
        + "\n"
        + reconcile_successor(reconcile)
        + "\n"
        + route_config(input_pin)
        + successor.rstrip()
        + ";\n"
        + tick_next
        + "\n"
        + verified
    )
    # This is a pre-first-capture inverse only; never erase execution/history.
    inverse = (
        _block(
            QUIET
            + """IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
 WHERE process_id LIKE 'B.EODHD.%')
 THEN RAISE EXCEPTION 'P01_CUTOVER_INVERSE_AFTER_CAPTURE'; END IF;"""
        )
        + previous_tick.rstrip()
        + ";\n"
        + legacy_def.rstrip()
        + ";\n"
        + f"DELETE FROM vault.secrets WHERE name IN ({NAMES_SQL});\n"
        + "".join(f"DROP FUNCTION {sig};\n" for sig in reversed(GENERIC))
        + exact_before
        + attribute_guard
        + cron_guard
    )
    return Cutover(forward, inverse)
