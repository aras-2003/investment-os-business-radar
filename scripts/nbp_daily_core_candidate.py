"""Exact incremental NBP daily core candidate; no production executor or activation."""

import json

from scripts.bronze_scope_v5_release import TARGET as BRONZE_V5
from scripts.release_evidence import LEDGER, SHA, digest, read_commit_file
from scripts.shared_bronze_release import CATALOG as BRONZE_CATALOG

EXTERNAL = {"BR-B-SHARED-05", "BR-C-SHARED-02", "BR-C-SHARED-07"}
MIGRATIONS = (
    (
        "BR-B-NBP-DAILY-01",
        "business-radar/bronze/nbp/parse_daily_pair_v1.sql",
        "2fcdcfaf45137b7090b54fa656e6d70e500f5589296c7d7ab10ce522c8fbf736",
        (),
    ),
    (
        "BR-B-NBP-DAILY-02",
        "business-radar/bronze/nbp/capture_daily_pair_v1.sql",
        "4a306bf334389c1271adaa6c93aaa336c1db6a03f1131a458b3cf8cf98354e11",
        ("BR-B-SHARED-05", "BR-B-NBP-DAILY-01"),
    ),
    (
        "BR-C-SHARED-08",
        "business-radar/control-plane/audit/execution_schema_v2.sql",
        "096bde3ff6671301896514c04a3962fa01b31f1cd9914eed285bce2ed1698723",
        ("BR-C-SHARED-02",),
    ),
    (
        "BR-C-NBP-01",
        "business-radar/control-plane/orchestration/dispatch_nbp_pair_v1.sql",
        "7a88884e7371a32ae154454123d73ad2fa8afb9292c1d230333d029004536cef",
        ("BR-C-SHARED-08", "BR-B-NBP-DAILY-02"),
    ),
    (
        "BR-C-NBP-02",
        "business-radar/control-plane/orchestration/read_nbp_pair_v1.sql",
        "c31920501ada7eb895b8613ab1a40440be7465df26122226257dc3ae286cb312",
        ("BR-C-SHARED-08", "BR-C-NBP-01"),
    ),
    (
        "BR-C-NBP-03",
        "business-radar/control-plane/audit/bind_nbp_pair_receipt_v1.sql",
        "54e61f3d6d97a77cd184a92cf3e6239c9ad79e82a47e51b0485465e57974c235",
        ("BR-C-NBP-02", "BR-B-NBP-DAILY-02"),
    ),
    (
        "BR-C-NBP-04",
        "business-radar/control-plane/audit/bind_nbp_pair_failure_v1.sql",
        "bc1416a50357b0a03c54dd21c5f10586cbd81d65bfe7809cb650e85fd3ebef50",
        ("BR-C-NBP-02",),
    ),
    (
        "BR-C-NBP-05",
        "business-radar/control-plane/orchestration/finalize_nbp_pair_v1.sql",
        "202df5d6c11e9249cb1f80a34f9859d589e581cc6522a954c15eb11ec982c112",
        ("BR-C-NBP-03", "BR-B-NBP-DAILY-02"),
    ),
    (
        "BR-C-NBP-06",
        "business-radar/control-plane/orchestration/finish_nbp_pair_v1.sql",
        "55738254e8d7e8fcba9439dac36f81b2cf7b1f54c8e05ac9583da0265336dab9",
        ("BR-C-NBP-05", "BR-C-NBP-04"),
    ),
    (
        "BR-C-NBP-07",
        "business-radar/control-plane/audit/route_nbp_pair_receipts_v1.sql",
        "98c3b204ceb52b001d0b89e61b1c894057f80ad8b94e25006c59cf97edef2228",
        ("BR-C-NBP-03", "BR-C-NBP-04"),
    ),
    (
        "BR-C-SHARED-09",
        "business-radar/control-plane/orchestration/tick_v2.sql",
        "245010176e8483d66989b1f52a30c941341761821205315bbb03cc3728e8bd59",
        ("BR-C-SHARED-07", "BR-C-SHARED-08", "BR-C-NBP-01", "BR-C-NBP-06", "BR-C-NBP-07"),
    ),
)
NEW_FUNCTIONS = (
    "br_nbp_parse_daily_pair_v1(text,text,date)",
    "br_bronze_nbp_capture_daily_pair_v1(date,text,text,timestamptz)",
    "br_control_dispatch_nbp_pair_v1()",
    "br_control_read_nbp_pair_v1(uuid)",
    "br_nbp_bind_pair_receipt_v1()",
    "br_nbp_bind_pair_failure_v1()",
    "br_control_finalize_nbp_pair_v1(uuid)",
    "br_control_finish_nbp_pair_v1(uuid)",
)
OLD_FUNCTIONS = (
    "investment_os_internal.br_control_plan_next_action_v1(boolean,boolean,boolean,boolean,boolean)",
    "investment_os_internal.br_control_claim_execution_v1(uuid,text,text)",
    "investment_os_internal.br_bronze_treasury_capture_snapshot_v1(bytea,text,timestamptz)",
    "investment_os_internal.br_control_dispatch_execution_v1(text)",
    "investment_os_internal.br_control_finalize_execution_v2(uuid)",
    "radar_runtime.bind_worker_receipt_v1()",
    "radar_runtime.bind_attempt_archive_identity_v1()",
    "public.decision_radar_occurrence_queue_v1(timestamptz)",
    "public.decision_radar_warsaw_slot_v1(timestamptz,text)",
    "public.decision_radar_global_input_valid_v1(bigint,timestamptz)",
)
TICK = "investment_os_internal.br_control_tick_v1()"
NEW_SIGNATURES = ", ".join("'investment_os_internal." + item + "'" for item in NEW_FUNCTIONS)
OLD_SIGNATURES = ", ".join("'" + item + "'" for item in OLD_FUNCTIONS)
ALL_SIGNATURES = NEW_SIGNATURES + ", '" + TICK + "'"
EXECUTION = "investment_os_internal.br_control_execution_v1"


def function_catalog(signatures):
    return f"""SELECT encode(sha256(convert_to(
        coalesce(jsonb_agg(jsonb_build_array(s,pg_get_functiondef(p.oid),
          p.proowner::regrole::text,p.proacl::text) ORDER BY s)::text,'[]'),'UTF8')),'hex')
        FROM unnest(ARRAY[{signatures}]) s LEFT JOIN pg_proc p ON p.oid=to_regprocedure(s)"""


UNCHANGED_FUNCTIONS = function_catalog(OLD_SIGNATURES)
BASELINE_CATALOG = f"""SELECT encode(sha256(convert_to(jsonb_build_object(
    'bronze',({BRONZE_CATALOG}),
    'functions',({function_catalog(OLD_SIGNATURES + ", '" + TICK + "'")}),
    'execution_owner',c.relowner::regrole::text,'execution_acl',c.relacl::text,
    'execution_rls',c.relrowsecurity,'execution_force_rls',c.relforcerowsecurity,
    'columns',(SELECT jsonb_agg(jsonb_build_array(a.attname,
      format_type(a.atttypid,a.atttypmod),a.attnotnull,pg_get_expr(d.adbin,d.adrelid))
      ORDER BY a.attnum) FROM pg_attribute a LEFT JOIN pg_attrdef d
      ON d.adrelid=a.attrelid AND d.adnum=a.attnum
      WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped),
    'constraints',(SELECT jsonb_agg(jsonb_build_array(x.conname,pg_get_constraintdef(x.oid))
      ORDER BY x.conname) FROM pg_constraint x WHERE x.conrelid=c.oid),
    'legacy_trigger',(SELECT pg_get_triggerdef(t.oid) FROM pg_trigger t
      WHERE t.tgrelid='public.decision_radar_ingestion_receipts'::regclass
        AND t.tgname='decision_radar_bind_auto_worker_receipt_v1'),
    'pg_net',(SELECT extversion FROM pg_extension WHERE extname='pg_net'),
    'pg_cron',(SELECT extversion FROM pg_extension WHERE extname='pg_cron')
    )::text,'UTF8')),'hex') FROM pg_class c WHERE c.oid='{EXECUTION}'::regclass"""
# Only the touched catalog is compared between TEST and PROD; the legacy
# function bodies and ACLs are independently bound to each target baseline.
TARGET_SHAPE = BASELINE_CATALOG.replace(
    function_catalog(OLD_SIGNATURES + ", '" + TICK + "'"), function_catalog(ALL_SIGNATURES)
)
TARGET_CATALOG = f"""SELECT encode(sha256(convert_to(jsonb_build_object(
    'shape',({TARGET_SHAPE}),
    'triggers',(SELECT jsonb_agg(jsonb_build_array(t.tgname,t.tgenabled,pg_get_triggerdef(t.oid))
      ORDER BY t.tgname) FROM pg_trigger t
      WHERE t.tgrelid='public.decision_radar_ingestion_receipts'::regclass
        AND t.tgname IN ('decision_radar_bind_auto_worker_receipt_v1',
            'br_nbp_bind_pair_success_v1','br_nbp_bind_pair_failure_v1')),
    'execution_client_access',(SELECT bool_or(has_table_privilege(r.oid,'{EXECUTION}',
        'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
        OR has_any_column_privilege(r.oid,'{EXECUTION}','SELECT,INSERT,UPDATE,REFERENCES'))
        FROM pg_roles r WHERE r.rolname IN ('anon','authenticated','service_role'))
    )::text,'UTF8')),'hex')"""
PRESERVE = f"""SELECT encode(sha256(convert_to(jsonb_build_object(
    'executions',(SELECT coalesce(jsonb_agg(to_jsonb(e)-ARRAY[
      'transport_kind','response_role','secondary_request_id','secondary_response_role',
      'expected_date','occurrence_id'] ORDER BY execution_id),'[]') FROM {EXECUTION} e),
    'facts',(SELECT coalesce(jsonb_agg(to_jsonb(o) ORDER BY observation_id),'[]')
      FROM public.market_observations o WHERE indicator_code LIKE 'DR_RAW_NBP_%'),
    'captures',(SELECT coalesce(jsonb_agg(jsonb_build_array(capture_id,body_sha256,
      octet_length(body),encode(sha256(body),'hex')) ORDER BY capture_id),'[]')
      FROM investment_os_internal.br_bronze_capture_v1),
    'sources',(SELECT coalesce(jsonb_agg(to_jsonb(s) ORDER BY candidate_id),'[]')
      FROM public.market_source_candidates s WHERE indicator_code LIKE 'DR_RAW_NBP_%'),
    'indicators',(SELECT coalesce(jsonb_agg(to_jsonb(i) ORDER BY indicator_code),'[]')
      FROM public.market_indicators i WHERE indicator_code LIKE 'DR_RAW_NBP_%'),
    'cron',(SELECT coalesce(jsonb_agg(to_jsonb(j) ORDER BY jobid),'[]') FROM cron.job j)
    )::text,'UTF8')),'hex')"""
SETUP = """BEGIN;
SET LOCAL search_path=pg_catalog;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='60s';
SELECT set_config('br.release.expected_baseline', :'expected_baseline', true);
"""
PRE = f"""DO $guard$
BEGIN
    IF current_user<>'postgres' OR current_database()<>'postgres'
       OR NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended('B.TREASURY.CAPTURE.001',0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended('B.NBP.CAPTURE.001',0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended('radar_runtime.nbp_tick_v1',0))
    THEN RAISE EXCEPTION 'NBP_DAILY_CORE_BUSY'; END IF;
    IF current_setting('br.release.expected_baseline') !~ '^[0-9a-f]{{64}}$'
       OR ({BASELINE_CATALOG}) IS DISTINCT FROM current_setting('br.release.expected_baseline')
       OR ({BRONZE_CATALOG}) IS DISTINCT FROM '{BRONZE_V5}'
       OR EXISTS(SELECT 1 FROM unnest(ARRAY[{OLD_SIGNATURES},'{TICK}']) s
           WHERE to_regprocedure(s) IS NULL)
       OR EXISTS(SELECT 1 FROM unnest(ARRAY[{NEW_SIGNATURES}]) s
           WHERE to_regprocedure(s) IS NOT NULL)
       OR EXISTS(SELECT 1 FROM {EXECUTION} WHERE state='REQUESTED')
       OR EXISTS(SELECT 1 FROM radar_runtime.nbp_fetch_log WHERE status='REQUESTED')
       OR EXISTS(SELECT 1 FROM vault.secrets WHERE name='br_control_nbp_daily_route_v1')
       OR EXISTS(SELECT 1 FROM vault.decrypted_secrets WHERE name='br_control_treasury_route_v1'
           AND decrypted_secret::jsonb->'enabled' IS DISTINCT FROM 'false'::jsonb)
       OR (SELECT count(*) FROM cron.job WHERE jobname='business-radar-control-plane'
           OR command LIKE '%br_control_tick_v1%')<>1
       OR NOT EXISTS(SELECT 1 FROM cron.job WHERE jobname='business-radar-control-plane'
           AND schedule='*/5 * * * *' AND command='SELECT {TICK};'
           AND username='postgres' AND database='postgres' AND NOT active)
       OR EXISTS(SELECT 1 FROM information_schema.columns WHERE
           table_schema='investment_os_internal' AND table_name='br_control_execution_v1'
           AND column_name='transport_kind')
    THEN RAISE EXCEPTION 'NBP_DAILY_CORE_BASELINE'; END IF;
    PERFORM set_config('br.release.preserve',({PRESERVE}),true);
    PERFORM set_config('br.release.unchanged_functions',({UNCHANGED_FUNCTIONS}),true);
END
$guard$;
"""
POST = f"""DO $verify$
DECLARE
    outcome jsonb;
BEGIN
    IF ({PRESERVE}) IS DISTINCT FROM current_setting('br.release.preserve')
       OR ({UNCHANGED_FUNCTIONS}) IS DISTINCT FROM current_setting('br.release.unchanged_functions')
       OR ({BRONZE_CATALOG}) IS DISTINCT FROM '{BRONZE_V5}'
       OR EXISTS(SELECT 1 FROM {EXECUTION} WHERE transport_kind<>'EDGE_CLAIM')
       OR EXISTS(SELECT 1 FROM unnest(ARRAY[{ALL_SIGNATURES}]) s
           WHERE to_regprocedure(s) IS NULL
              OR NOT EXISTS(SELECT 1 FROM pg_proc p WHERE p.oid=to_regprocedure(s)
                    AND NOT p.prosecdef AND p.proowner=current_user::regrole)
              OR EXISTS(SELECT 1 FROM pg_roles r
                    WHERE r.rolname IN ('anon','authenticated','service_role')
                      AND has_function_privilege(r.oid,to_regprocedure(s),'EXECUTE')))
       OR (SELECT count(*) FROM pg_trigger WHERE tgrelid='public.decision_radar_ingestion_receipts'::regclass
           AND tgname IN ('decision_radar_bind_auto_worker_receipt_v1',
               'br_nbp_bind_pair_success_v1','br_nbp_bind_pair_failure_v1') AND tgenabled='O')<>3
       OR EXISTS(SELECT 1 FROM vault.secrets WHERE name='br_control_nbp_daily_route_v1')
    THEN RAISE EXCEPTION 'NBP_DAILY_CORE_PRESERVATION'; END IF;
    outcome:=investment_os_internal.br_control_tick_v1();
    IF outcome->>'status' IS DISTINCT FROM 'IDLE'
       OR outcome->>'nbp' IS DISTINCT FROM 'BLOCKED_CONFIGURATION'
       OR ({PRESERVE}) IS DISTINCT FROM current_setting('br.release.preserve')
    THEN RAISE EXCEPTION 'NBP_DAILY_CORE_DISABLED_TICK'; END IF;
END
$verify$;
"""


def make_forward(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid NBP daily core commit")
    ledger = json.loads(read(commit, LEDGER))
    if ledger.get("scope") != "PUBLIC_TEST_REHEARSAL_ONLY":
        raise ValueError("Unqualified migration scope")
    wanted = {row[0] for row in MIGRATIONS}
    rows = [row for row in ledger["migrations"] if row["id"] in wanted]
    if [row["id"] for row in rows] != [row[0] for row in MIGRATIONS]:
        raise ValueError("NBP core migration order or coverage mismatch")
    seen = set(EXTERNAL)
    sources = []
    for row, (identity, path, sha, dependencies) in zip(rows, MIGRATIONS, strict=True):
        raw = read(commit, path)
        if (
            row["id"] != identity
            or row["path"] != path
            or row["status"] != "TEST_ONLY"
            or tuple(row["depends_on"]) != dependencies
            or not set(dependencies) <= seen
            or not 0 < len(raw) <= 32768
            or digest(raw) != sha
            or row["sha256"] != sha
        ):
            raise ValueError("NBP core exact bytes or dependencies mismatch")
        seen.add(identity)
        sources.append(raw.decode())
    return SETUP + PRE + "\n".join(sources) + POST + "COMMIT;\n"


def candidate_digest(commit):
    return digest(make_forward(commit).encode())
