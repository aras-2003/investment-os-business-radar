"""Deterministic Treasury disabled-core candidate; no deployment or activation authority."""

import json

from scripts.release_evidence import LEDGER, SHA, digest, read_commit_file
from scripts.shared_bronze_release import CATALOG as BRONZE_CATALOG

# Shared Bronze already exists on the target: do not replay its create/alter migrations.
EXTERNAL = {"BR-B-SHARED-02"}
MIGRATIONS = (
    (
        "BR-B-TREASURY-01",
        "business-radar/bronze/treasury/parse_snapshot_v1.sql",
        "027639edcbeb1896cdb09daf3059df6b60c272f475e42d1ef529b0ee3705855c",
        [],
    ),
    (
        "BR-C-SHARED-01",
        "business-radar/control-plane/orchestration/plan_next_action_v1.sql",
        "c232a1821f73d35e7e7331b7957d0440ea291d5a606f39679ea0edbe8f6bcae7",
        [],
    ),
    (
        "BR-C-SHARED-02",
        "business-radar/control-plane/audit/execution_schema_v1.sql",
        "3b3a6100a6a4f7698b37ec04508c473af746ef9a158cd26c9181842cdfac8f00",
        [],
    ),
    (
        "BR-C-SHARED-03",
        "business-radar/control-plane/orchestration/claim_execution_v1.sql",
        "b597c95f622758fffa434bfe927f1176fb40f52b637e9e0a1713100a071be351",
        ["BR-C-SHARED-02"],
    ),
    (
        "BR-B-TREASURY-02",
        "business-radar/bronze/treasury/capture_snapshot_v1.sql",
        "711a8bab5f6c016bebd8f61c56f1e300e2d15db169dc91383ed6867d484bf093",
        ["BR-B-TREASURY-01", "BR-B-SHARED-02"],
    ),
    (
        "BR-C-SHARED-04",
        "business-radar/control-plane/orchestration/dispatch_execution_v1.sql",
        "6a968d57fe9bcdb485259951ac8c27997f6ff67066ab4404fea9ce4d46ffa0ff",
        ["BR-C-SHARED-01", "BR-C-SHARED-02", "BR-C-SHARED-03", "BR-B-TREASURY-02"],
    ),
    (
        "BR-C-SHARED-05",
        "business-radar/control-plane/orchestration/finalize_execution_v1.sql",
        "12392eeedc58a4b1ca6c483eae8af9935d73c04962b29dc92fe9f855802ab80f",
        ["BR-C-SHARED-02", "BR-C-SHARED-03", "BR-C-SHARED-04", "BR-B-TREASURY-02"],
    ),
    (
        "BR-C-SHARED-06",
        "business-radar/control-plane/orchestration/finalize_execution_v2.sql",
        "ee63ad59f11d404423bc6cf4b04b9480434459ba42ea4f32bf99d3143d705878",
        ["BR-C-SHARED-05"],
    ),
    (
        "BR-C-SHARED-07",
        "business-radar/control-plane/orchestration/tick_v1.sql",
        "20b86c5733223c538c70ede74b4f3742a9cee241245eb2abb9562acd85dc5926",
        ["BR-C-SHARED-02", "BR-C-SHARED-04", "BR-C-SHARED-06"],
    ),
)
FUNCTIONS = (
    "br_bronze_treasury_parse_snapshot_v1(text,date)",
    "br_control_plan_next_action_v1(boolean,boolean,boolean,boolean,boolean)",
    "br_control_claim_execution_v1(uuid,text,text)",
    "br_bronze_treasury_capture_snapshot_v1(bytea,text,timestamptz)",
    "br_control_dispatch_execution_v1(text)",
    "br_control_finalize_execution_v1(uuid)",
    "br_control_finalize_execution_v2(uuid)",
    "br_control_tick_v1()",
)
SIGNATURES = ",\n        ".join("'investment_os_internal." + item + "'" for item in FUNCTIONS)
RELATION = "investment_os_internal.br_control_execution_v1"

GUARD = f"""BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
SELECT set_config('br.release.expected_bronze', :'expected_bronze', true);
DO $guard$
BEGIN
    IF current_user <> 'postgres' OR current_database() <> 'postgres'
       OR current_setting('br.release.expected_bronze') !~ '^[0-9a-f]{{64}}$'
       OR ({BRONZE_CATALOG}) IS DISTINCT FROM current_setting('br.release.expected_bronze')
       OR to_regclass('{RELATION}') IS NOT NULL
       OR to_regprocedure('public.br_worker_claim_treasury_v1(uuid,text)') IS NOT NULL
       OR to_regnamespace('br_worker_private') IS NOT NULL
       OR EXISTS (SELECT 1 FROM unnest(ARRAY[
        {SIGNATURES}
       ]) s WHERE to_regprocedure(s) IS NOT NULL)
       OR EXISTS (SELECT 1 FROM vault.secrets WHERE name='br_control_treasury_route_v1')
       OR NOT pg_try_advisory_xact_lock(hashtextextended('br.treasury.core.release',0))
    THEN RAISE EXCEPTION 'TREASURY_CORE_TARGET_DRIFT'; END IF;
END;
$guard$;
"""
VERIFY = f"""DO $verify$
BEGIN
    IF ({BRONZE_CATALOG}) IS DISTINCT FROM current_setting('br.release.expected_bronze')
       OR to_regclass('{RELATION}') IS NULL
       OR EXISTS (SELECT 1 FROM {RELATION})
       OR NOT (SELECT relrowsecurity FROM pg_class WHERE oid='{RELATION}'::regclass)
       OR EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
           WHERE has_any_column_privilege(r,'{RELATION}','SELECT,INSERT,UPDATE')
              OR has_table_privilege(r,'{RELATION}','DELETE,TRUNCATE'))
       OR EXISTS (SELECT 1 FROM unnest(ARRAY[
        {SIGNATURES}
       ]) s WHERE to_regprocedure(s) IS NULL
          OR NOT EXISTS (SELECT 1 FROM pg_proc p WHERE p.oid=to_regprocedure(s)
              AND NOT p.prosecdef AND p.proowner=current_user::regrole)
          OR EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
              WHERE has_function_privilege(r,to_regprocedure(s),'EXECUTE')))
       OR to_regprocedure('public.br_worker_claim_treasury_v1(uuid,text)') IS NOT NULL
       OR EXISTS (SELECT 1 FROM vault.secrets WHERE name='br_control_treasury_route_v1')
       OR investment_os_internal.br_control_tick_v1()->>'status'
           IS DISTINCT FROM 'BLOCKED_CONFIGURATION'
    THEN RAISE EXCEPTION 'TREASURY_CORE_POSTCONDITION'; END IF;
END;
$verify$;
"""


def make_forward(commit, read_file=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid Treasury candidate commit")
    ledger = json.loads(read_file(commit, LEDGER))
    if ledger.get("scope") != "PUBLIC_TEST_REHEARSAL_ONLY":
        raise ValueError("Unqualified Treasury migration scope")
    wanted = {row[0] for row in MIGRATIONS}
    rows = [row for row in ledger["migrations"] if row["id"] in wanted]
    if [row["id"] for row in rows] != [row[0] for row in MIGRATIONS]:
        raise ValueError("Treasury candidate order or coverage mismatch")
    seen = set(EXTERNAL)
    sources = []
    for row, (identity, path, sha, dependencies) in zip(rows, MIGRATIONS, strict=True):
        raw = read_file(commit, path)
        if (
            row["id"] != identity
            or row["path"] != path
            or row["status"] != "TEST_ONLY"
            or row["depends_on"] != dependencies
            or not set(dependencies) <= seen
            or not 0 < len(raw) <= 32768
            or digest(raw) != sha
            or row["sha256"] != sha
        ):
            raise ValueError("Treasury candidate exact bytes or dependencies mismatch")
        seen.add(identity)
        sources.append(raw.decode())
    return GUARD + "\n".join(sources) + VERIFY + "COMMIT;\n"
