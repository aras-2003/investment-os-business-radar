"""Run the reviewed NBP forward package only after protected GitHub approval."""

import io
import json
import os
import re
import subprocess
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.build_nbp_cutover import SOURCES, WRAPPER_BODY, make_candidate
from scripts.check_managed_egress_scope import assess_scope
from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.release_evidence import digest, read_commit_file
from scripts.release_packages import unwrap_evidence

MD5 = re.compile(r"[0-9a-f]{32}")
DEPENDENCIES = (
    "public.decision_radar_record_global_run_v1(text,timestamptz)",
    "public.decision_radar_business_snapshot_v1(timestamptz)",
    "public.decision_radar_global_metrics_v1(timestamptz)",
    "public.decision_radar_record_occurrence_attempt_v1(bigint,text,uuid,text)",
    "public.decision_radar_ingest_qualified_global_v1(text,text,jsonb)",
    "public.decision_radar_record_due_failure_v1(text,bigint[],text,text,text)",
    "public.decision_radar_occurrence_queue_v1(timestamptz)",
    "radar_runtime.parse_nbp_usd_v1(text,text)",
)
REVIEW_ITEMS = {
    "source_inventory",
    "dependency_and_schema_parity",
    "isolated_test_and_idempotency",
    "business_regression_and_lineage",
    "performance_and_storage",
    "rollback_and_runtime_verification",
    "application_release_admission",
}


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != "NBP_PRODUCTION_RELEASE_V1"
        or evidence["commit"] != commit
        or evidence["candidate_sha256"] != candidate
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or not MD5.fullmatch(evidence["legacy_md5"])
    ):
        raise ValueError("private release identity")
    timestamp = datetime.fromisoformat(evidence["reviewed_at"])
    if not timestamp.tzinfo or not 0 <= (now - timestamp).total_seconds() <= 86400:
        raise ValueError("private evidence freshness")
    dependencies = evidence["dependencies"]
    if set(dependencies) != set(DEPENDENCIES) or not all(
        MD5.fullmatch(value) for value in dependencies.values()
    ):
        raise ValueError("private dependency fingerprints")
    reviews = evidence["reviews"]
    if set(reviews) != REVIEW_ITEMS or not all(
        isinstance(value, str) and value.strip() for value in reviews.values()
    ):
        raise ValueError("private review references")


def psql(env, sql, *args):
    result = subprocess.run(
        ["psql", "-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1", *args],
        input=sql,
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=True,
    )
    return result.stdout.strip()


def database_env(evidence, certificate):
    target = evidence["project_ref"]
    host = os.environ["BR_PROD_DB_HOST"]
    if not re.fullmatch(r"aws-[0-9]+-[a-z0-9-]+\.pooler\.supabase\.com", host):
        raise ValueError("expected Supabase session pooler hostname")
    password = os.environ["BR_PROD_DB_PASSWORD"]
    if not password or not certificate.is_file():
        raise ValueError("missing private database credential")
    return {
        "PATH": os.environ["PATH"],
        "PGHOST": host,
        "PGPORT": "5432",
        "PGDATABASE": "postgres",
        "PGUSER": f"postgres.{target}",
        "PGPASSWORD": password,
        "PGSSLMODE": "verify-full",
        "PGSSLROOTCERT": str(certificate),
        "PGCONNECT_TIMEOUT": "10",
        "PGOPTIONS": "-c statement_timeout=60000 -c lock_timeout=5000",
    }


def dependency_guard(evidence):
    # All interpolated identifiers are fixed constants; digests were validated.
    checks = [
        f"md5(pg_get_functiondef(to_regprocedure('{name}'))) IS DISTINCT FROM '{value}'"
        for name, value in evidence["dependencies"].items()
    ]
    return (
        "DO $deps$ BEGIN IF "
        + " OR ".join(checks)
        + " THEN RAISE EXCEPTION 'NBP_DEPENDENCY_DRIFT'; END IF; END $deps$;\n"
    )


def verify_database(env, evidence, commit):
    catalog_sql = read_commit_file(commit, "tests/fixtures/managed_egress_catalog.sql").decode()
    catalog = json.loads(psql(env, "BEGIN READ ONLY;\n" + catalog_sql + "\nROLLBACK;"))
    status, _ = assess_scope(
        catalog,
        evidence["managed_egress"],
        family="NBP_FX",
        target_ref=evidence["project_ref"],
        commit=commit,
        now=datetime.now(timezone.utc),
    )
    if status != "READY_FOR_SCOPED_REVIEW":
        raise ValueError("managed egress not qualified")
    psql(env, "BEGIN READ ONLY;\n" + dependency_guard(evidence) + "ROLLBACK;")
    if psql(env, "SELECT current_user = 'postgres' AND current_database() = 'postgres';") != "t":
        raise ValueError("unexpected database role")


def verify_installed(env, commit, legacy_md5):
    rows = json.loads(
        psql(
            env,
            """
SELECT jsonb_object_agg(p.proname, p.prosrc)
FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
WHERE n.nspname='investment_os_internal' AND p.proname LIKE 'br_bronze_nbp_%';
""",
        )
    )
    expected = {}
    for path in SOURCES:
        sql = read_commit_file(commit, path).decode()
        name = re.search(r"CREATE FUNCTION investment_os_internal\.(\w+)\(", sql)[1]
        expected[name] = sql.split("$$")[1]
    if rows != expected:
        raise ValueError("deployed function body drift")
    result = psql(
        env,
        """
SELECT (SELECT prosrc FROM pg_proc WHERE oid='radar_runtime.nbp_tick_v1(boolean)'::regprocedure)
    = :'wrapper'
AND md5(replace(pg_get_functiondef('radar_runtime.nbp_tick_legacy_v1(boolean)'::regprocedure),
    'FUNCTION radar_runtime.nbp_tick_legacy_v1(', 'FUNCTION radar_runtime.nbp_tick_v1(')) = :'legacy_md5'
AND (SELECT count(*) FROM cron.job WHERE active
    AND command='select radar_runtime.nbp_tick_v1(false);') = 1;
""",
        "-v",
        f"wrapper={WRAPPER_BODY}",
        "-v",
        f"legacy_md5={legacy_md5}",
    )
    if result != "t":
        raise ValueError("deployed entry or scheduler drift")


def main():
    write_started = False
    try:
        # Re-verify actual approval in the same protected job.
        if protection_main(["--approved"]) != 0:
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], "NBP", commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        raw = make_candidate(commit)
        if digest(raw) != candidate:
            raise ValueError("candidate digest drift")
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            forward = archive.read("forward.sql").decode()
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            verify_database(env, evidence, commit)
            # Guard in the same SQL transaction as the unmodified package bytes.
            # The package BEGIN inside this transaction is a harmless nested-BEGIN warning.
            prefix = "BEGIN;\nSET LOCAL search_path=pg_catalog;\n" + dependency_guard(evidence)
            exact_main(commit)
            write_started = True
            psql(env, prefix + forward, "-v", f"legacy_md5={evidence['legacy_md5']}")
            verify_installed(env, commit, evidence["legacy_md5"])
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
        zipfile.BadZipFile,
    ):
        if write_started:
            print("BLOCKED: production outcome must be reconciled; do not retry automatically")
        else:
            print("BLOCKED: private release preflight failed (details redacted)")
        return 1
    print(f"DDL VERIFIED: NBP commit {commit}, candidate {candidate}")
    print("RUNTIME VERIFICATION PENDING: observe the existing scheduler's next natural cycle")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
