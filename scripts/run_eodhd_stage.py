"""Actual rollback-only EODHD stage rehearsal in the isolated CI PostgreSQL container."""

import json
import subprocess

from scripts.eodhd_runtime_bridge import MASKED_STAGE, SCHEMA_FINGERPRINT
from scripts.eodhd_runtime_bridge import prepare as prepare_runtime_bridge
from scripts.eodhd_runtime_bridge_release import execute as execute_runtime_bridge
from scripts.eodhd_stage_corrective import STAGE_FINGERPRINT, prepare_corrective
from scripts.eodhd_stage_executor import SCOPE, execute, prepare_plan
from scripts.eodhd_stage_release import CRON, digest, prepare_rehearsal
from scripts.eodhd_stage_scope import EXPRESSION, union_block
from scripts.eodhd_stage_target import (
    inventory_sql,
    prepare_target_corrective,
    prepare_target_rehearsal,
)
from scripts.run_eodhd_claim import verified

CATALOG = """
SELECT jsonb_build_array(
 (SELECT jsonb_agg(to_jsonb(c) ORDER BY c.oid)
  FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname IN ('investment_os_internal','public','cron')),
 (SELECT jsonb_agg(to_jsonb(p) ORDER BY p.oid)
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
  WHERE n.nspname IN ('investment_os_internal','public','cron')),
 (SELECT jsonb_agg(to_jsonb(t) ORDER BY t.oid)
  FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
  JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname='investment_os_internal'),
 (SELECT jsonb_agg(jsonb_build_array(k.conrelid,k.conname,pg_get_constraintdef(k.oid),
          k.convalidated,k.condeferrable,k.condeferred) ORDER BY k.conrelid,k.conname)
  FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid
  JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname='investment_os_internal'),
 (SELECT jsonb_agg(to_jsonb(j) ORDER BY jobid) FROM cron.job j)
);
"""
COUNTS = """
SELECT jsonb_build_array(
 (SELECT count(*) FROM investment_os_internal.br_control_execution_v1),
 (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1),
 (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1),
 (SELECT count(*) FROM investment_os_internal.eodhd_quota_daily),
 (SELECT count(*) FROM investment_os_internal.eodhd_capture_transport_tickets_v1),
 (SELECT count(*) FROM investment_os_internal.eodhd_vintage_receipts),
 (SELECT count(*) FROM public.decision_radar_scoped_raw_facts),
 (SELECT jsonb_agg(jsonb_build_array(capture_id,source_profile,body_sha256) ORDER BY capture_id)
  FROM investment_os_internal.br_bronze_capture_v1)
);
"""
CRON_FIXTURE = b"""
CREATE SCHEMA cron;
CREATE TABLE cron.job(jobid int PRIMARY KEY, active boolean NOT NULL, command text NOT NULL);
INSERT INTO cron.job VALUES (1,true,'synthetic legacy schedule');
"""


def run_stage(container, ledger, profiles, dependencies):
    """Reuse exact shared schema migration pins, not any P01 stage SQL, as the baseline."""
    db = "p01_eodhd_stage_admission"
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", db], check=True)
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db]
    chunks = []
    for key in ("approved_route", "claim_reserve", "finalizer"):
        profile = profiles[f"bounded_eodhd_{key}_v1"]
        chunks.append(verified(profile["dependency_fixture"], profile["dependency_fixture_sha256"]))
    by_id = {entry["id"]: entry for entry in ledger["migrations"]}
    for key, path, source_sha in dependencies:
        if "EODHD" in key:
            continue
        entry = by_id[key]
        if (entry["path"], entry["sha256"], entry["status"]) != (path, source_sha, "TEST_ONLY"):
            raise ValueError(f"Unverified stage baseline {key}")
        chunks.append(verified(path, source_sha))
    publisher = profiles["bounded_eodhd_publish_event_v1"]
    chunks.append(verified(publisher["dependency_fixture"], publisher["dependency_fixture_sha256"]))
    chunks.append(CRON_FIXTURE)
    subprocess.run(cmd + ["--single-transaction"], input=b"\n".join(chunks), check=True, timeout=30)
    before = subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    plan = prepare_rehearsal(commit)
    for attempt in range(1, 3):
        subprocess.run(cmd, input=plan.sql.encode(), check=True, timeout=60)
        after = subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30)
        if after != before:
            raise ValueError("EODHD stage rollback catalog or data count drift")
        print(f"PASS: EODHD_STAGE rollback {attempt}/2, catalog/cron and data counts unchanged")
    print(f"PASS: EODHD_STAGE exact rollback SQL SHA256 {plan.sql_sha256}")
    run_union(cmd, commit, dependencies, plan)
    run_corrective(cmd, commit)


# Only a disposable CI substitute for the independently installed SEC source.
# The production definition is never exported or reconstructed in the public repo.
SEC_BASELINE = f"""
DO $synthetic_sec$
DECLARE prior text := ({EXPRESSION});
BEGIN
 EXECUTE format('ALTER TABLE investment_os_internal.br_bronze_capture_v1 '
  'DROP CONSTRAINT capture_source_scope, ADD CONSTRAINT capture_source_scope '
  'CHECK ((%s) OR (source_profile=%L AND source_url=%L AND media_type=%L))',
  prior,'SEC_DAILY_INDEX_TEXT_V1','https://fixture.invalid/sec/index','text/plain');
END $synthetic_sec$;
"""
SEC_ASSERT = """
INSERT INTO investment_os_internal.br_bronze_capture_v1
 (source_profile,source_url,retrieved_at,media_type,parser_version,body)
 VALUES('SEC_DAILY_INDEX_TEXT_V1','https://fixture.invalid/sec/index',
 clock_timestamp()-interval '1 minute','text/plain','1.0.0',decode('6162','hex'));
DO $assert_sec$
BEGIN
 BEGIN
  INSERT INTO investment_os_internal.br_bronze_capture_v1
   (source_profile,source_url,retrieved_at,media_type,parser_version,body)
   VALUES('SEC_DAILY_INDEX_TEXT_V1','https://fixture.invalid/denied',
   clock_timestamp()-interval '1 minute','text/plain','1.0.0',decode('6163','hex'));
  RAISE EXCEPTION 'SYNTHETIC_SEC_ACCEPTED_INVALID';
 EXCEPTION WHEN check_violation THEN NULL;
 END;
END $assert_sec$;
"""


def run_union(cmd, commit, dependencies, plan):
    """Prove the additive scope direction on synthetic v7+SEC, not the live database."""
    _, path, raw_sha = next(item for item in dependencies if item[0] == "BR-B-SHARED-07")
    subprocess.run(
        cmd + ["--single-transaction"],
        input=verified(path, raw_sha) + SEC_BASELINE.encode(),
        check=True,
        timeout=30,
    )
    fingerprint = (
        subprocess.check_output(
            cmd,
            input=f"SELECT encode(sha256(convert_to(({EXPRESSION}),'UTF8')),'hex');".encode(),
            timeout=30,
        )
        .decode()
        .strip()
    )
    before = subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30)
    eodhd_fixture = verified(
        "tests/fixtures/eodhd_scope_v8_parity.sql",
        "3bc6883d302f1149bcf204ad0cd0fec2f1304107548dcc11cfb37a84e9df3efc",
    ).decode()
    sql = (
        "BEGIN;\nSET LOCAL lock_timeout='3s';\nSET LOCAL statement_timeout='30s';\n"
        + union_block(commit, fingerprint)
        + SEC_ASSERT
        + eodhd_fixture
        + plan.sql.removeprefix("BEGIN;\n").removesuffix("ROLLBACK;\n")
        + "ROLLBACK;\n"
    )
    subprocess.run(cmd, input=sql.encode(), check=True, timeout=60)
    if subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30) != before:
        raise ValueError("EODHD plus SEC scope rollback drift")
    print(
        "PASS: EODHD additive scope preserves synthetic SEC accept/deny, eight EODHD "
        "listings, eight denials and stage rollback"
    )


def _commit_synthetic(sql):
    """Only invoked by the disposable CI runner, never by any release path."""
    if not sql.endswith("ROLLBACK;\n"):
        raise ValueError("Unexpected rehearsal boundary")
    return sql.removesuffix("ROLLBACK;\n") + "COMMIT;\n"


def _run_denial(cmd, sql, marker):
    result = subprocess.run(cmd, input=sql.encode(), capture_output=True, timeout=60)
    if result.returncode == 0 or marker.encode() not in result.stderr:
        raise ValueError(f"Expected corrective denial missing: {marker}")


def assert_corrective_readback(before, after):
    """Compare committed inverse logically; pg_class.relhastriggers is a lazy hint.

    Exact pg_trigger rows are compared independently. Only the two FK parent
    relations can acquire a stale false-to-true hint when stage FKs are dropped.
    All other catalog fields, relation identities, data and cron remain strict.
    """
    prior_catalog, prior_counts = map(json.loads, before.decode().splitlines())
    final_catalog, final_counts = map(json.loads, after.decode().splitlines())
    parents = {"br_bronze_retrieval_event_v1", "eodhd_vintage_receipts"}
    prior_relations = {row["oid"]: row for row in prior_catalog[0]}
    for row in final_catalog[0]:
        prior = prior_relations.get(row["oid"])
        if (
            prior is not None
            and prior["relname"] in parents
            and prior["relhastriggers"] is False
            and row["relhastriggers"] is True
        ):
            row["relhastriggers"] = False
            print(f"INFO: retained PostgreSQL trigger hint on {prior['relname']}")
    sections = ("relation", "function", "trigger", "constraint", "cron")
    differences = [
        name
        for name, old, new in zip(sections, prior_catalog, final_catalog, strict=True)
        if old != new
    ]
    if prior_counts != final_counts:
        differences.append("data")
    if differences:
        for row in final_catalog[0]:
            prior = prior_relations.get(row["oid"])
            if prior is not None and prior != row:
                fields = sorted(key for key in prior if prior[key] != row.get(key))
                print(f"DIFF: synthetic relation {prior['relname']}: {fields}")
        raise ValueError(f"EODHD corrective roundtrip drift: {', '.join(differences)}")


def run_runtime_bridge(cmd, commit, receipt, cron):
    # Only the disposable PostgreSQL fixture gets a synthetic schema and route cleanup.
    # The actual planner never changes schema grants or source authority.
    subprocess.run(
        cmd,
        input=b"""CREATE SCHEMA IF NOT EXISTS br_worker_private;
REVOKE ALL ON SCHEMA br_worker_private FROM PUBLIC,anon,authenticated,service_role;
GRANT USAGE ON SCHEMA br_worker_private TO service_role;
""",
        check=True,
        timeout=30,
    )
    fixture = """BEGIN;
DELETE FROM vault.decrypted_secrets WHERE name ~ '^br_control_eodhd_route_.*_v1$';
"""
    before = subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30)
    masked, schema = (
        subprocess.check_output(
            cmd,
            input=f"SELECT ({MASKED_STAGE}); SELECT ({SCHEMA_FINGERPRINT});".encode(),
            timeout=30,
        )
        .decode()
        .splitlines()
    )
    plan = prepare_runtime_bridge(
        commit, receipt["installed"], receipt["preserved"], cron, masked, schema
    )
    probe = """SET LOCAL ROLE service_role;
SET LOCAL request.jwt.claims='{"role":"service_role"}';
DO $probe$ BEGIN
 IF public.br_worker_claim_eodhd_v1('00000000-0000-4000-8000-000000000099',repeat('a',64))
    ->'allowed' IS DISTINCT FROM 'false'::jsonb THEN RAISE EXCEPTION 'P01_RUNTIME_DENIED_CLAIM'; END IF;
END $probe$;
RESET ROLE;
"""
    sql = fixture + plan.setup.removeprefix("BEGIN;\n") + plan.forward + plan.verify
    sql += probe + plan.inverse + plan.restored + "ROLLBACK;\n"
    subprocess.run(cmd, input=sql.encode(), check=True, timeout=60)
    wrong = prepare_runtime_bridge(commit, "0" * 64, receipt["preserved"], cron, masked, schema)
    _run_denial(cmd, fixture + wrong.rehearsal().removeprefix("BEGIN;\n"), "P01_RUNTIME_BASELINE")
    _run_denial(
        cmd,
        fixture
        + "GRANT CREATE ON SCHEMA br_worker_private TO service_role;\n"
        + plan.rehearsal().removeprefix("BEGIN;\n"),
        "P01_RUNTIME_BOUNDARY",
    )
    if subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30) != before:
        raise ValueError("Runtime bridge rehearsal changed stage or data")
    print("PASS: P01 runtime bridge v2 forward/inverse rollback, ACL and nonexistent claim denial")
    run_runtime_commit(cmd, plan, before)


def run_runtime_commit(cmd, plan, before):
    # Synthetic fixture only: save and clear route rows to exercise the exact executor.
    def run(sql):
        return subprocess.check_output(cmd, input=sql.encode(), timeout=60).decode().strip()

    run("""CREATE TABLE vault.p01_saved_routes AS
 SELECT * FROM vault.decrypted_secrets WHERE name ~ '^br_control_eodhd_route_.*_v1$';
 DELETE FROM vault.decrypted_secrets WHERE name ~ '^br_control_eodhd_route_.*_v1$';""")
    started = []
    receipt = execute_runtime_bridge(
        plan, authorize=lambda: True, run=run, before_commit=lambda: started.append(True)
    )
    if len(receipt) != 64 or started != [True]:
        raise ValueError("Synthetic runtime bridge commit missing")
    run("BEGIN;\n" + plan.verify + plan.inverse + plan.restored + "COMMIT;\n")
    run(
        "INSERT INTO vault.decrypted_secrets SELECT * FROM vault.p01_saved_routes;"
        "DROP TABLE vault.p01_saved_routes;"
    )
    if subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30) != before:
        raise ValueError("Runtime bridge commit/inverse changed stage or data")
    print("PASS: P01 protected runtime bridge executor commit, independent readback and inverse")


def run_corrective(cmd, commit):
    # Existing SEC data must survive committed stage and committed inverse.
    subprocess.run(
        cmd + ["--single-transaction"], input=SEC_ASSERT.encode(), check=True, timeout=30
    )
    before = subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30)
    prior = (
        subprocess.check_output(cmd, input=(EXPRESSION + ";").encode(), timeout=30).decode().strip()
    )
    baseline = digest(prior.encode())
    rows = json.loads(
        subprocess.check_output(cmd, input=(inventory_sql() + ";").encode(), timeout=30)
    )
    wrong = [dict(row) for row in rows]
    wrong[0]["acl_sha"] = "0" * 64
    _run_denial(
        cmd, prepare_target_rehearsal(commit, baseline, wrong), "P01_TARGET_DEPENDENCY_DRIFT"
    )
    if subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30) != before:
        raise ValueError("Target dependency denial altered baseline")
    cron = subprocess.check_output(cmd, input=(CRON + ";").encode(), timeout=30).decode().strip()
    inputs = json.dumps(
        {
            "schema_version": 1,
            "scope": SCOPE,
            "public_source_commit": commit,
            "qualification_sha256": digest(b"synthetic CI only"),
            "baseline_sha256": baseline,
            "prior_scope": prior,
            "dependencies": rows,
            "cron_sha256": cron,
        }
    ).encode()
    target = prepare_plan(commit, inputs, digest(inputs))
    calls = []

    def authorize():
        # CI only: this runner owns a disposable PostgreSQL instance; never PROD.
        calls.append("synthetic authorization")
        return True

    def before_commit():
        calls.append("synthetic commit")

    def run(sql):
        return subprocess.check_output(cmd, input=sql.encode(), timeout=60).decode().strip()

    receipt, evidence = execute(target, authorize=authorize, before_commit=before_commit, run=run)
    if calls != ["synthetic authorization", "synthetic authorization", "synthetic commit"]:
        raise ValueError("Unexpected synthetic execution order")
    if len(evidence) != 64:
        raise ValueError("Missing sanitized commit evidence")
    print("PASS: P01 executor forward/inverse rollback, guarded commit and independent readback")
    installed = (
        subprocess.check_output(cmd, input=(STAGE_FINGERPRINT + ";").encode(), timeout=30)
        .decode()
        .strip()
    )
    if receipt["installed"] != installed:
        raise ValueError("Installed fingerprint differs from in-transaction receipt")
    run_runtime_bridge(cmd, commit, receipt, cron)
    inverse = prepare_target_corrective(commit, prior, baseline, rows, receipt)
    staged = subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30)
    _run_denial(cmd, prepare_corrective(prior, baseline, "0" * 64), "P01_CORRECTIVE_STAGE_DRIFT")
    if subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30) != staged:
        raise ValueError("Drift denial altered committed stage")
    grant = "GRANT SELECT ON investment_os_internal.eodhd_quota_daily TO service_role;\n"
    _run_denial(
        cmd,
        "BEGIN;\n" + grant + inverse.removeprefix("BEGIN;\n"),
        "P01_TARGET_INVERSE_DEPENDENCY_DRIFT",
    )
    if subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30) != staged:
        raise ValueError("ACL denial altered committed stage")
    column_grant = (
        "GRANT SELECT(execution_id) ON "
        "investment_os_internal.br_eodhd_current_result_v1 TO service_role;\n"
    )
    _run_denial(
        cmd,
        "BEGIN;\n" + column_grant + inverse.removeprefix("BEGIN;\n"),
        "P01_CORRECTIVE_STAGE_DRIFT",
    )
    if subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30) != staged:
        raise ValueError("Stage column ACL denial altered committed stage")
    insert = """
INSERT INTO investment_os_internal.br_bronze_capture_v1
 (source_profile,source_url,retrieved_at,media_type,parser_version,body)
 SELECT 'EODHD_CURRENT_EOD_V1','https://eodhd.com/api/eod/IUIT.LSE?from='
 ||to_char((t AT TIME ZONE 'UTC')::date-365,'YYYY-MM-DD')
 ||'&to='||to_char((t AT TIME ZONE 'UTC')::date-1,'YYYY-MM-DD')
 ||'&period=d&order=a&fmt=json',t,'application/json','1.0.0',decode('7b7d','hex')
 FROM (SELECT clock_timestamp()-interval '1 minute' AS t) s;
"""
    _run_denial(
        cmd, "BEGIN;\n" + insert + inverse.removeprefix("BEGIN;\n"), "P01_CORRECTIVE_NOT_INACTIVE"
    )
    if subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30) != staged:
        raise ValueError("Data denial altered committed stage")
    subprocess.run(cmd, input=_commit_synthetic(inverse).encode(), check=True, timeout=60)
    after = subprocess.check_output(cmd, input=(CATALOG + COUNTS).encode(), timeout=30)
    assert_corrective_readback(before, after)
    print(
        "PASS: EODHD committed inactive stage and corrective roundtrip; "
        "SEC data, catalog and cron preserved; drift/data denials PASS"
    )
    print(
        "PASS: exact target pins, receipt readback, dependency ACL denial and full inverse readback"
    )
