"""Generate an immutable, rollback-only EODHD_STAGE SQL rehearsal for TEST.

No database connection, deployment authorization, transport, or provider call.
"""

import argparse
import hashlib
import json
import re
import subprocess
from dataclasses import dataclass

PACKAGE = "EODHD_STAGE"
PIN = "architecture/P01-EODHD-STAGE-SOURCES.json"
PIN_SHA256 = "556e1716c5e9c4da193e64c0132a1aa0c06a949251ed5819540b6cc1c2be7e70"
LEDGER = "architecture/migrations.json"
SHA = re.compile(r"[0-9a-f]{40}")
FUNCTIONS = (
    "br_control_guard_eodhd_v1()",
    "br_bronze_eodhd_decode_close_v1(bytea,text,date[])",
    "br_eodhd_approved_route_v1(text)",
    "br_eodhd_claim_and_reserve_v1(uuid,text)",
    "br_eodhd_finalize_receipt_v1(uuid)",
    "br_silver_eodhd_verify_current_v1(text,date,date,timestamptz,timestamptz,jsonb,jsonb)",
    "br_silver_eodhd_prepare_event_v1(uuid,timestamptz,jsonb)",
    "br_silver_eodhd_publish_event_v1(uuid,jsonb)",
)
SCHEMA = "investment_os_internal"
TABLE = f"{SCHEMA}.br_eodhd_current_result_v1"
EXECUTION = f"{SCHEMA}.br_control_execution_v1"
CRON = """SELECT encode(sha256(convert_to(
    coalesce(jsonb_agg(to_jsonb(j) ORDER BY jobid)::text,'[]'),'UTF8')),'hex')
    FROM cron.job j"""
PREREQUISITE_RELATIONS = (
    "br_control_execution_v1",
    "br_bronze_retrieval_event_v1",
    "br_bronze_capture_v1",
    "eodhd_capture_transport_tickets_v1",
    "eodhd_quota_daily",
    "eodhd_series_gate",
    "eodhd_vintage_receipts",
)
PREREQUISITE_FUNCTIONS = (
    f"{SCHEMA}.br_control_claim_execution_v1(uuid,text,text)",
    f"{SCHEMA}.br_control_guard_etfiq_scope_v1()",
    f"{SCHEMA}.eodhd_expected_sessions_v1(text,date,date)",
    "public.decision_radar_eodhd_ingestion_plan_v1(text)",
    "public.decision_radar_eodhd_reserve_quota_v1(integer)",
    "public.decision_radar_eodhd_read_vintage_v1(text,text,timestamptz)",
    "public.decision_radar_eodhd_ingest_capture_v1(text,date,date,timestamptz,jsonb)",
)
ROLES = ("anon", "authenticated", "service_role")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read_commit_file(commit, path):
    return subprocess.check_output(["git", "show", f"{commit}:{path}"])


@dataclass(frozen=True)
class RehearsalPlan:
    commit: str
    manifest_sha256: str
    sql: str

    @property
    def sql_sha256(self):
        return digest(self.sql.encode("utf-8"))


def _check_entry(item, by_id, read, commit):
    entry = by_id[item["id"]]
    if (
        entry["status"] != "TEST_ONLY"
        or any(entry[k] != item[k] for k in ("path", "sha256", "depends_on"))
        or entry["path"].split("/")[0] != "business-radar"
    ):
        raise ValueError(f"Ledger drift: {item['id']}")
    raw = read(commit, item["path"])
    if digest(raw) != item["sha256"]:
        raise ValueError(f"Source digest drift: {item['id']}")
    return raw.decode("utf-8")


def _preflight():
    checks = [
        f"IF to_regclass('{SCHEMA}.{name}') IS NULL THEN "
        f"RAISE EXCEPTION 'P01_STAGE_MISSING_{name.upper()}'; END IF;"
        for name in PREREQUISITE_RELATIONS
    ]
    checks.extend(
        f"IF to_regclass('{name}') IS NULL THEN "
        "RAISE EXCEPTION 'P01_STAGE_MISSING_LEGACY_RELATION'; END IF;"
        for name in (
            "net._http_response",
            "public.market_source_candidates",
            "public.market_indicators",
            "vault.decrypted_secrets",
        )
    )
    checks.extend(
        f"IF to_regprocedure('{sig}') IS NULL THEN "
        "RAISE EXCEPTION 'P01_STAGE_MISSING_DEPENDENCY_FUNCTION'; END IF;"
        for sig in PREREQUISITE_FUNCTIONS
    )
    checks.extend(
        f"IF to_regprocedure('{SCHEMA}.{sig}') IS NOT NULL THEN "
        "RAISE EXCEPTION 'P01_STAGE_EXISTING_FUNCTION'; END IF;"
        for sig in FUNCTIONS
    )
    checks.append(
        f"IF to_regclass('{TABLE}') IS NOT NULL THEN "
        "RAISE EXCEPTION 'P01_STAGE_EXISTING_RESULT'; END IF;"
    )
    checks.append(
        "IF to_regprocedure('public.br_worker_claim_eodhd_v1(uuid,text)') IS NOT NULL "
        "OR to_regprocedure('br_worker_private.claim_eodhd_v1(uuid,text)') IS NOT NULL "
        "THEN RAISE EXCEPTION 'P01_STAGE_EXISTING_BRIDGE'; END IF;"
    )
    return (
        "DO $p01_stage_pre$ BEGIN\n "
        + "\n ".join(checks)
        + f"\n PERFORM set_config('br.p01.stage.cron_sha', ({CRON}), true);\n"
        "END $p01_stage_pre$;\n"
    )


def _readback():
    checks = []
    for sig in FUNCTIONS:
        qualified = f"{SCHEMA}.{sig}"
        checks.append(
            f"IF to_regprocedure('{qualified}') IS NULL OR EXISTS (SELECT 1 "
            "FROM pg_proc p WHERE p.oid=to_regprocedure("
            f"'{qualified}') AND (p.prosecdef OR EXISTS (SELECT 1 "
            "FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a "
            "WHERE a.grantee=0 AND a.privilege_type='EXECUTE'))) THEN "
            "RAISE EXCEPTION 'P01_STAGE_FUNCTION_SECURITY'; END IF;"
        )
        for role in ROLES:
            checks.append(
                f"IF has_function_privilege('{role}','{qualified}','EXECUTE') "
                "THEN RAISE EXCEPTION 'P01_STAGE_FUNCTION_ACL'; END IF;"
            )
    checks.append(
        f"IF NOT EXISTS (SELECT 1 FROM pg_class WHERE oid=to_regclass('{TABLE}') "
        "AND relrowsecurity) THEN RAISE EXCEPTION 'P01_STAGE_RLS'; END IF;"
    )
    checks.append(
        f"IF EXISTS (SELECT 1 FROM pg_class c CROSS JOIN LATERAL "
        "aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a "
        f"WHERE c.oid=to_regclass('{TABLE}') AND a.grantee=0) "
        "THEN RAISE EXCEPTION 'P01_STAGE_PUBLIC_TABLE_ACL'; END IF;"
    )
    for role in ROLES:
        checks.append(
            f"IF has_table_privilege('{role}','{TABLE}',"
            "'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') "
            "THEN RAISE EXCEPTION 'P01_STAGE_TABLE_ACL'; END IF;"
        )
    checks.append(
        f"IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid=to_regclass('{EXECUTION}') "
        "AND tgname='br_control_guard_eodhd_v1' AND tgenabled='O' "
        f"AND tgfoid=to_regprocedure('{SCHEMA}.{FUNCTIONS[0]}')) "
        "THEN RAISE EXCEPTION 'P01_STAGE_TRIGGER'; END IF;"
    )
    checks.append(
        f"IF EXISTS (SELECT 1 FROM {TABLE}) "
        "THEN RAISE EXCEPTION 'P01_STAGE_UNEXPECTED_DATA'; END IF;"
    )
    checks.append(
        f"IF ({CRON}) IS DISTINCT FROM current_setting('br.p01.stage.cron_sha',true) "
        "THEN RAISE EXCEPTION 'P01_STAGE_CRON_DRIFT'; END IF;"
    )
    return "DO $p01_stage_post$ BEGIN\n " + "\n ".join(checks) + "\nEND $p01_stage_post$;\n"


def prepare_rehearsal(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Full immutable Git commit required")
    raw = read(commit, PIN)
    if digest(raw) != PIN_SHA256:
        raise ValueError("EODHD stage manifest drift")
    manifest = json.loads(raw)
    ledger = json.loads(read(commit, LEDGER))
    if ledger["scope"] != "PUBLIC_TEST_REHEARSAL_ONLY":
        raise ValueError("Unexpected migration ledger scope")
    by_id = {}
    for entry in ledger["migrations"]:
        if entry["id"] in by_id:
            raise ValueError("Duplicate migration identity")
        by_id[entry["id"]] = entry
    seen = set()
    for item in manifest["prerequisites"]:
        _check_entry(item, by_id, read, commit)
        seen.add(item["id"])
    body = []
    for item in manifest["sources"]:
        if item["id"] in seen or not set(item["depends_on"]) <= seen:
            raise ValueError("Missing or out-of-order stage dependency")
        body.append(_check_entry(item, by_id, read, commit))
        seen.add(item["id"])
    # The pinned fragments contain only create-only P01 DDL and revocations.
    # No bridge, scheduler or route activation fragment is ever composed.
    sql = (
        "BEGIN;\nSET LOCAL lock_timeout='3s';\nSET LOCAL statement_timeout='30s';\n"
        + _preflight()
        + "\n".join(body)
        + "\n"
        + _readback()
        + "ROLLBACK;\n"
    )
    return RehearsalPlan(commit, PIN_SHA256, sql)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--sql", action="store_true", help="Print rollback-only SQL")
    args = parser.parse_args()
    plan = prepare_rehearsal(args.commit)
    if args.sql:
        print(plan.sql, end="")
    else:
        print(
            json.dumps(
                {
                    "package": PACKAGE,
                    "commit": plan.commit,
                    "manifest_sha256": plan.manifest_sha256,
                    "sql_sha256": plan.sql_sha256,
                    "status": "REHEARSAL_ONLY_NOT_DEPLOYABLE",
                },
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
