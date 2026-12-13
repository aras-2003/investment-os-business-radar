"""Generate the bounded BLS cutover transaction; default to rollback."""

import argparse
import json
import re
from pathlib import Path

from scripts.bls_cutover_patches import PATCHES
from scripts.nbp_daily_core_candidate import function_catalog
from scripts.release_evidence import LEDGER, SHA, digest, read_commit_file

ARTIFACTS = (
    (
        "BR-C-SHARED-11",
        "business-radar/control-plane/audit/execution_schema_v3.sql",
        "1cd2b05e2e69f546ad232fe989cabbfe41676f4b22c352ea5b78c0068b7b281a",
    ),
    (
        "BR-B-BLS-02",
        "business-radar/bronze/bls/parse_current_v1.sql",
        "6f2979f6bb1831f143e7d37dac747726fbf89e5d084859016bc93099e7f62972",
    ),
    (
        "BR-B-BLS-03",
        "business-radar/bronze/bls/capture_current_v1.sql",
        "74edea4cdb92e05ed717deb9a71db849bb6afefe2a3b4e85dd6b04ec7bdfc61b",
    ),
    (
        "BR-B-BLS-04",
        "business-radar/bronze/bls/capture_current_v2.sql",
        "ab815898064eb5b40ddcd253d10d088805172f8caabdeabdaf09e8c3dc9df619",
    ),
    (
        "BR-C-BLS-01",
        "business-radar/control-plane/orchestration/select_bls_scope_v1.sql",
        "29f6b82ae6dcada68ee520fc5e8f0761c86f90fcaaa11c5dae3d176228461022",
    ),
    (
        "BR-C-BLS-02",
        "business-radar/control-plane/orchestration/dispatch_bls_single_v1.sql",
        "17dbf7cdc5a3b5ce30543a850353a800c8c33c756d0f48054fe3b352a28eeafd",
    ),
    (
        "BR-C-BLS-03",
        "business-radar/control-plane/orchestration/read_bls_single_v1.sql",
        "e947db10ab989a6c8a26175817dd6e12b0b822d4c6cbc44bc1c7b6a643c861e7",
    ),
    (
        "BR-S-BLS-02",
        "business-radar/silver/bls/plan_current_v1.sql",
        "1bc3a93618214d1bb6b3357d19e859e43dfe628f47b00c704f219ec20d009c29",
    ),
    (
        "BR-C-BLS-04",
        "business-radar/control-plane/audit/bind_bls_single_receipt_v1.sql",
        "a15e6f2d23982143f74323996561aebab6a4cc3b05aeebfc1e7ed2c89945ad23",
    ),
    (
        "BR-C-BLS-05",
        "business-radar/control-plane/orchestration/publish_bls_single_v1.sql",
        "22a96915fbad6b3c147888e412239a4be04e58bc9348daae471361376c64d0f4",
    ),
    (
        "BR-C-BLS-06",
        "business-radar/control-plane/audit/bind_bls_single_failure_v1.sql",
        "69b012d5026728fcf792b1989181e1d2b635c577ff02c4409166914cfdda37eb",
    ),
    (
        "BR-C-BLS-07",
        "business-radar/control-plane/orchestration/finish_bls_single_v1.sql",
        "1d4a982a56f804e1372be97403d6bdfbf3662aae23d0c4a827f9cec1ff2da820",
    ),
    (
        "BR-C-SHARED-12",
        "business-radar/control-plane/orchestration/tick_v4.sql",
        "d3b256f41cbbec40f6ab19167a46608c24cd2bfa8a3b05eec0758a1353c50bd2",
    ),
)
ROUTE = "scripts/templates/bls_single_receipt_route.sql.in"
ROUTE_HASH = "9c110cd156bf4cc00cab89d0bff1e39f42f7f7d75b50154392768557a8968040"
TEMPLATE = "scripts/templates/bls_current_activation.sql.in"
SETTINGS = (
    "baseline",
    "macro_html_tick_v1_before",
    "macro_html_tick_v1_after",
    "bind_attempt_archive_identity_v1_before",
    "bind_attempt_archive_identity_v1_after",
    "runtime_health_v1_before",
    "runtime_health_v1_after",
)
TICK = "investment_os_internal.br_control_tick_v1()"
EXECUTION = "investment_os_internal.br_control_execution_v1"
SIGNATURES = {
    "br_control_guard_bls_scope_v1": "",
    "br_bronze_bls_parse_current_v1": "text,date",
    "br_bronze_bls_capture_current_v1": "bytea,text,timestamptz,date",
    "br_control_select_bls_scope_v1": "timestamptz,timestamptz",
    "br_control_dispatch_bls_single_v1": "",
    "br_control_read_bls_single_v1": "uuid",
    "br_silver_bls_plan_current_v1": "uuid,date,text,bigint[],timestamptz",
    "br_bls_bind_single_receipt_v1": "",
    "br_control_publish_bls_single_v1": "uuid",
    "br_bls_bind_single_failure_v1": "",
    "br_control_finish_bls_single_v1": "uuid",
    "br_control_tick_v1": "",
}
NEW = tuple(
    f"investment_os_internal.{name}({args})"
    for name, args in SIGNATURES.items()
    if name != "br_control_tick_v1"
)
PRIVATE = tuple(f"radar_runtime.{name}()" for name in PATCHES)
DEPS = (
    "investment_os_internal.br_bronze_bls_request_body_v1(date)",
    "investment_os_internal.br_control_dispatch_execution_v1(text)",
    "investment_os_internal.br_control_finalize_execution_v2(uuid)",
    "investment_os_internal.br_control_dispatch_nbp_pair_v1()",
    "investment_os_internal.br_control_finish_nbp_pair_v1(uuid)",
    "radar_runtime.bind_worker_receipt_v1()",
    "radar_runtime.record_report_slot_v1()",
    "public.decision_radar_occurrence_queue_v1(timestamptz)",
    "public.decision_radar_global_input_valid_v1(bigint,timestamptz)",
    "public.decision_radar_warsaw_slot_v1(timestamptz,text)",
)


def literal(value):
    return "'" + value.replace("'", "''") + "'"


def signatures(values):
    return ", ".join(literal(value) for value in values)


UNCHANGED = function_catalog(signatures(DEPS))
BASELINE = f"""SELECT encode(sha256(convert_to(jsonb_build_object(
    'deps',({UNCHANGED}),
    'touched',({function_catalog(signatures((*PRIVATE, TICK)))}),
    'owner',c.relowner::regrole::text,'acl',c.relacl::text,
    'rls',c.relrowsecurity,'force_rls',c.relforcerowsecurity,
    'columns',(SELECT jsonb_agg(jsonb_build_array(a.attname,
      format_type(a.atttypid,a.atttypmod),a.attnotnull,pg_get_expr(d.adbin,d.adrelid))
      ORDER BY a.attnum) FROM pg_attribute a LEFT JOIN pg_attrdef d
      ON d.adrelid=a.attrelid AND d.adnum=a.attnum
      WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped),
    'constraints',(SELECT jsonb_agg(jsonb_build_array(x.conname,pg_get_constraintdef(x.oid))
      ORDER BY x.conname) FROM pg_constraint x WHERE x.conrelid=c.oid),
    'triggers',(SELECT jsonb_agg(jsonb_build_array(t.tgname,t.tgenabled,pg_get_triggerdef(t.oid))
      ORDER BY t.tgname) FROM pg_trigger t WHERE NOT t.tgisinternal AND t.tgrelid IN
      (c.oid,'public.decision_radar_ingestion_receipts'::regclass,
       'public.decision_radar_occurrence_attempts'::regclass))
    )::text,'UTF8')),'hex') FROM pg_class c WHERE c.oid='{EXECUTION}'::regclass"""
PRESERVE = f"""SELECT encode(sha256(convert_to(jsonb_build_object(
    'deps',({UNCHANGED}),
    'acl',(SELECT jsonb_agg(jsonb_build_array(p.oid,p.proowner,p.proacl,p.prosecdef,
      p.proconfig,p.provolatile,p.prorettype) ORDER BY p.oid) FROM pg_proc p
      WHERE p.oid IN (SELECT to_regprocedure(s) FROM unnest(ARRAY[{signatures((*PRIVATE, TICK))}]) s)),
    'executions',(SELECT coalesce(jsonb_agg(to_jsonb(e)-ARRAY[
      'occurrence_ids','expected_period','release_reference'] ORDER BY execution_id),'[]')
      FROM {EXECUTION} e),
    'captures',(SELECT coalesce(jsonb_agg(jsonb_build_array(capture_id,body_sha256,
      octet_length(body),encode(sha256(body),'hex')) ORDER BY capture_id),'[]')
      FROM investment_os_internal.br_bronze_capture_v1),
    'facts',(SELECT coalesce(jsonb_agg(to_jsonb(o) ORDER BY observation_id),'[]')
      FROM public.market_observations o WHERE indicator_code IN
      ('DR_RAW_PAYROLL_LEVEL','DR_RAW_PAYROLL_CHANGE','DR_RAW_UNEMP_RATE')),
    'receipts',(SELECT coalesce(jsonb_agg(to_jsonb(r) ORDER BY receipt_id),'[]')
      FROM public.decision_radar_ingestion_receipts r WHERE indicator_code IN
      ('DR_RAW_PAYROLL_LEVEL','DR_RAW_PAYROLL_CHANGE','DR_RAW_UNEMP_RATE')),
    'attempts',(SELECT coalesce(jsonb_agg(to_jsonb(a) ORDER BY a.occurrence_id,a.slot_at),'[]')
      FROM public.decision_radar_occurrence_attempts a
      JOIN public.decision_radar_source_occurrences o USING(occurrence_id)
      WHERE o.source_group='BLS_EMP'),
    'jobs',(SELECT coalesce(jsonb_agg(to_jsonb(j) ORDER BY jobid),'[]') FROM cron.job j),
    'routes',(SELECT coalesce(jsonb_agg(to_jsonb(v) ORDER BY id),'[]')
      FROM vault.secrets v WHERE name LIKE 'br_control_%route_v1'
      AND name<>'br_control_bls_current_route_v1')
    )::text,'UTF8')),'hex')"""
SETUP = """BEGIN;
SET LOCAL search_path=pg_catalog;
SET LOCAL standard_conforming_strings=on;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='60s';
"""


def source_files(commit, read):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid BLS commit")
    rows = json.loads(read(commit, LEDGER))["migrations"]
    result = []
    for identity, path, expected in ARTIFACTS:
        row = next(item for item in rows if item["id"] == identity)
        raw = read(commit, path)
        if (
            row["path"] != path
            or row["status"] != "TEST_ONLY"
            or row["sha256"] != expected
            or digest(raw) != expected
        ):
            raise ValueError("BLS migration drift")
        result.append(raw.decode())
    raw = read(commit, ROUTE)
    if digest(raw) != ROUTE_HASH:
        raise ValueError("BLS receipt route drift")
    return result, raw.decode()


def patch_sql():
    statements = []
    for name, pairs in PATCHES.items():
        sig = f"radar_runtime.{name}()"
        statements.append(f"""DO $patch$
DECLARE d text; a text; b text;
BEGIN
    SELECT pg_get_functiondef(to_regprocedure('{sig}')) INTO d;
    IF encode(sha256(convert_to(d,'UTF8')),'hex')
        IS DISTINCT FROM current_setting('br.bls.{name}_before')
    THEN RAISE EXCEPTION 'BLS_PATCH_BASELINE'; END IF;""")
        for anchor, replacement in pairs:
            statements.append(f"""    a:={literal(anchor)};
    b:={literal(replacement)};
    IF (length(d)-length(replace(d,a,'')))/length(a)<>1 OR strpos(d,b)>0
    THEN RAISE EXCEPTION 'BLS_PATCH_ANCHOR'; END IF;
    d:=replace(d,a,b);""")
        statements.append(f"""    IF encode(sha256(convert_to(d,'UTF8')),'hex')
        IS DISTINCT FROM current_setting('br.bls.{name}_after')
    THEN RAISE EXCEPTION 'BLS_PATCH_TARGET'; END IF;
    EXECUTE d;
    IF encode(sha256(convert_to(pg_get_functiondef(to_regprocedure('{sig}')),'UTF8')),'hex')
        IS DISTINCT FROM current_setting('br.bls.{name}_after')
    THEN RAISE EXCEPTION 'BLS_PATCH_CATALOG'; END IF;
END;
$patch$;""")
    return "\n".join(statements)


def function_checks(sources):
    bodies = {}
    for sql in sources:
        name = re.search(r"CREATE (?:OR REPLACE )?FUNCTION investment_os_internal\.(\w+)\(", sql)[1]
        delimiter = re.search(r"AS (\$[A-Za-z_]*\$)\n", sql)[1]
        bodies[name] = sql.split("AS " + delimiter, 1)[1].split(delimiter + ";", 1)[0]
    if set(bodies) != set(SIGNATURES):
        raise ValueError("Unexpected BLS function set")
    checks = []
    for name, body in bodies.items():
        sig = f"investment_os_internal.{name}({SIGNATURES[name]})"
        checks.append(f"""DO $check$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_proc WHERE oid=to_regprocedure('{sig}')
        AND prosrc={literal(body)} AND proowner='postgres'::regrole AND NOT prosecdef
        AND proconfig=ARRAY['search_path=""'])
       OR EXISTS(SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
          AND has_function_privilege(oid,to_regprocedure('{sig}'),'EXECUTE'))
    THEN RAISE EXCEPTION 'BLS_ACTIVATION_FUNCTION'; END IF;
END;
$check$;""")
    return "\n".join(checks)


def make_candidate(commit, read=read_commit_file):
    sources, route = source_files(commit, read)
    template = read(commit, TEMPLATE).decode()
    replacements = {
        "@BASELINE@": BASELINE,
        "@PRESERVE@": PRESERVE,
        "@NEW_SIGNATURES@": signatures(NEW),
        "@REQUIRED_SIGNATURES@": signatures((*DEPS, *PRIVATE, TICK)),
        "@SOURCES@": "\n".join(sources[:-1]),
        "@PATCHES@": patch_sql(),
        "@ROUTE@": route,
        "@TICK@": sources[-1],
        "@FUNCTION_CHECKS@": function_checks(sources),
    }
    for marker, value in replacements.items():
        if template.count(marker) != (2 if marker == "@PRESERVE@" else 1):
            raise ValueError("BLS activation template drift")
        template = template.replace(marker, value)
    setup = SETUP + "".join(
        f"SELECT set_config('br.bls.{key}', :'{key}', true);\n" for key in SETTINGS
    )
    return setup + template + "\nROLLBACK;\n"


def make_forward(commit, read=read_commit_file):
    sql = make_candidate(commit, read)
    if not sql.endswith("ROLLBACK;\n") or "COMMIT;" in sql:
        raise ValueError("Invalid BLS transaction boundary")
    return sql.removesuffix("ROLLBACK;\n") + "COMMIT;\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sql = make_candidate(args.commit).encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(sql)
    print(f"BLS current rollback-only CANDIDATE (not authorized): SHA256 {digest(sql)}")
    print(f"BLS_CURRENT_ACTIVATION candidate_sha256={digest(make_forward(args.commit).encode())}")


if __name__ == "__main__":
    main()
