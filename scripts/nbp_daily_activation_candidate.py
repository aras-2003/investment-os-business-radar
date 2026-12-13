"""Build the NBP daily cutover rehearsal; never authorize or execute production SQL."""

import argparse
import re
from pathlib import Path

from scripts.nbp_activation_monitoring import (
    FETCH_ANCHOR,
    FETCH_PATCH,
    PENDING_ANCHOR,
    PENDING_PATCH,
    SOURCE_ANCHOR,
    SOURCE_PATCH,
)
from scripts.nbp_daily_core_candidate import TARGET_CATALOG
from scripts.release_evidence import SHA, digest, read_commit_file

TEMPLATE = "scripts/templates/nbp_daily_activation_candidate.sql.in"
SETTINGS = ("core", "health_before", "health_after", "report_before", "report_after")
HEALTH = "radar_runtime.runtime_health_v1()"
REPORT = "radar_runtime.record_report_slot_v1()"
ACL = f"""SELECT jsonb_agg(jsonb_build_array(p.oid,p.proowner,p.proacl,p.prosecdef,
    p.proconfig,p.provolatile,p.prorettype) ORDER BY p.oid)::text
    FROM pg_proc p WHERE p.oid IN (to_regprocedure('{HEALTH}'),to_regprocedure('{REPORT}'))"""
PRESERVE = """SELECT encode(sha256(convert_to(jsonb_build_object(
    'facts',(SELECT coalesce(jsonb_agg(to_jsonb(o) ORDER BY observation_id),'[]')
        FROM public.market_observations o WHERE indicator_code LIKE 'DR_RAW_NBP_%'),
    'captures',(SELECT coalesce(jsonb_agg(jsonb_build_array(capture_id,body_sha256,
        octet_length(body),encode(sha256(body),'hex')) ORDER BY capture_id),'[]')
        FROM investment_os_internal.br_bronze_capture_v1),
    'executions',(SELECT coalesce(jsonb_agg(to_jsonb(e) ORDER BY execution_id),'[]')
        FROM investment_os_internal.br_control_execution_v1 e),
    'other_jobs',(SELECT coalesce(jsonb_agg(to_jsonb(j) ORDER BY jobid),'[]')
        FROM cron.job j WHERE jobname NOT IN ('business-radar-control-plane',
            'business-radar-nbp-autonomous'))
    )::text,'UTF8')),'hex')"""


def sql_literal(value):
    return "'" + value.replace("'", "''") + "'"


def exact_replace(variable, anchor, patch):
    a, b = sql_literal(anchor), sql_literal(patch)
    return f"""IF (length({variable})-length(replace({variable},{a},'')))/length({a})<>1
        OR strpos({variable},{b})>0 THEN RAISE EXCEPTION 'NBP_MONITORING_ANCHOR'; END IF;
    {variable}:=replace({variable},{a},{b});"""


def sha_check(variable, setting):
    return f"""encode(sha256(convert_to({variable},'UTF8')),'hex')
        IS DISTINCT FROM current_setting('br.activation.{setting}')"""


def monitoring_patch():
    return f"""IF ({TARGET_CATALOG}) IS DISTINCT FROM current_setting('br.activation.core')
        OR to_regprocedure('{HEALTH}') IS NULL OR to_regprocedure('{REPORT}') IS NULL
        OR EXISTS(SELECT 1 FROM pg_proc p
            WHERE p.oid IN (to_regprocedure('{HEALTH}'),to_regprocedure('{REPORT}'))
            AND (p.proowner<>current_user::regrole OR p.prosecdef))
        OR EXISTS(SELECT 1 FROM pg_roles x CROSS JOIN pg_proc p
            WHERE x.rolname IN ('anon','authenticated','service_role')
            AND p.oid IN (to_regprocedure('{HEALTH}'),to_regprocedure('{REPORT}'))
            AND has_function_privilege(x.oid,p.oid,'EXECUTE'))
    THEN RAISE EXCEPTION 'NBP_ACTIVATION_CORE_OR_ACL'; END IF;
    SELECT ({ACL}) INTO acl_before;
    h:=pg_get_functiondef(to_regprocedure('{HEALTH}'));
    r:=pg_get_functiondef(to_regprocedure('{REPORT}'));
    IF {sha_check("h", "health_before")} OR {sha_check("r", "report_before")}
    THEN RAISE EXCEPTION 'NBP_MONITORING_BASELINE'; END IF;
    {exact_replace("h", SOURCE_ANCHOR, SOURCE_PATCH)}
    {exact_replace("h", FETCH_ANCHOR, FETCH_PATCH)}
    {exact_replace("r", PENDING_ANCHOR, PENDING_PATCH)}
    IF {sha_check("h", "health_after")} OR {sha_check("r", "report_after")}
    THEN RAISE EXCEPTION 'NBP_MONITORING_TARGET'; END IF;
    EXECUTE h;
    EXECUTE r;
    SELECT ({ACL}) INTO acl_after;
    IF acl_after IS DISTINCT FROM acl_before
        OR {sha_check(f"pg_get_functiondef(to_regprocedure('{HEALTH}'))", "health_after")}
        OR {sha_check(f"pg_get_functiondef(to_regprocedure('{REPORT}'))", "report_after")}
    THEN RAISE EXCEPTION 'NBP_MONITORING_CATALOG'; END IF;"""


def make_candidate(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid activation commit")
    template = read(commit, TEMPLATE).decode()
    if template.count("@PRIVATE_MONITORING@") != 1 or template.count("@PRESERVE@") != 2:
        raise ValueError("Invalid activation template")
    body = template.replace("@PRIVATE_MONITORING@", monitoring_patch()).replace(
        "@PRESERVE@", "(" + PRESERVE + ")"
    )
    setup = "BEGIN;\nSET LOCAL search_path=pg_catalog;\n"
    setup += "SET LOCAL standard_conforming_strings=on;\n"
    setup += "SET LOCAL lock_timeout='5s';\nSET LOCAL statement_timeout='60s';\n"
    for setting in SETTINGS:
        if not re.fullmatch(r"[a-z_]+", setting):
            raise ValueError("Invalid setting")
        setup += f"SELECT set_config('br.activation.{setting}', :'{setting}', true);\n"
    return setup + body + "\nROLLBACK;\n"


def candidate_digest(commit, read=read_commit_file):
    return digest(make_candidate(commit, read).encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sql = make_candidate(args.commit).encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(sql)
    print(f"NBP daily rollback-only CANDIDATE (not authorized): SHA256 {digest(sql)}")


if __name__ == "__main__":
    main()
