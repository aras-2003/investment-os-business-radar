"""Actual rollback-only EODHD stage rehearsal in the isolated CI PostgreSQL container."""

import subprocess

from scripts.eodhd_stage_release import prepare_rehearsal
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
 (SELECT count(*) FROM public.decision_radar_scoped_raw_facts)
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
    for key, path, digest in dependencies:
        if "EODHD" in key:
            continue
        entry = by_id[key]
        if (entry["path"], entry["sha256"], entry["status"]) != (path, digest, "TEST_ONLY"):
            raise ValueError(f"Unverified stage baseline {key}")
        chunks.append(verified(path, digest))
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
