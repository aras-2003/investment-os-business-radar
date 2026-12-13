"""Run the exact rollback-only candidate against disposable PostgreSQL and real originals."""

import argparse
import subprocess
from pathlib import Path

from scripts.dol_history_package import CATALOG, PROFILE, SILVER, TABLE, build_candidate
from scripts.dol_history_replay import load_originals


def run(container, directory, scope_version=5):
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", "postgres"]

    def sql(body):
        result = subprocess.run(cmd, input=body, text=True, capture_output=True, timeout=120)
        if result.returncode:
            # Never include SQL or provider payloads in logs.
            raise ValueError("DOL_HISTORY_OFFLINE_SQL")
        return result.stdout.strip()

    sql(
        "CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN; "
        "CREATE ROLE service_role NOLOGIN; "
        "CREATE SCHEMA investment_os_internal; CREATE SCHEMA radar_runtime; "
        "CREATE FUNCTION radar_runtime.dol_tick_v1() RETURNS jsonb LANGUAGE sql "
        'AS $fixture$ SELECT \'{"status":"TEST_STUB"}\'::jsonb $fixture$;'
    )
    for version in range(1, scope_version + 1):
        path = Path(f"business-radar/bronze/shared/capture_schema_v{version}.sql")
        sql(path.read_text())
    sql(
        f"INSERT INTO {TABLE}(source_profile,source_url,retrieved_at,media_type,parser_version,body) "
        "VALUES ('US_TREASURY_STATIC','https://home.treasury.gov/sites/default/files/"
        "interest-rates/yield.xml',now(),'application/xml','1.0.0',convert_to('<test/>','UTF8'));"
    )
    baseline = sql("SET search_path=pg_catalog;\n" + CATALOG + ";")
    tick_digest = sql(
        "SELECT encode(sha256(convert_to(pg_get_functiondef("
        "'radar_runtime.dol_tick_v1()'::regprocedure),'UTF8')),'hex');"
    )
    captures, summary = load_originals(directory)
    base = Path(f"business-radar/bronze/shared/capture_schema_v{scope_version}.sql").read_bytes()
    # Synthetic timestamps for the isolated transport-free rehearsal only.
    stamps = ("2026-12-13T17:44:55.657+00:00", "2026-12-13T17:44:55.861+00:00")
    query = build_candidate(base, captures, stamps, baseline, tick_digest)
    sql(query)
    if sql("SET search_path=pg_catalog;\n" + CATALOG + ";") != baseline:
        raise ValueError("DOL_HISTORY_ROLLBACK_CATALOG")
    if sql(f"SELECT count(*) FROM {TABLE};") != "1":
        raise ValueError("DOL_HISTORY_ROLLBACK_BRONZE")
    if sql(f"SELECT to_regclass('{SILVER}') IS NULL;") != "t":
        raise ValueError("DOL_HISTORY_ROLLBACK_SILVER")
    if sql(f"SELECT count(*) FROM {TABLE} WHERE source_profile='{PROFILE}';") != "0":
        raise ValueError("DOL_HISTORY_ROLLBACK_PROFILE")
    invalid = build_candidate(base, captures, stamps, "0" * 64, tick_digest)
    result = subprocess.run(cmd, input=invalid, text=True, capture_output=True, timeout=120)
    if not result.returncode or "DOL_HISTORY_BASELINE" not in result.stderr:
        raise ValueError("DOL_HISTORY_BASELINE_GUARD")
    if sql("SET search_path=pg_catalog;\n" + CATALOG + ";") != baseline:
        raise ValueError("DOL_HISTORY_DRIFT_ROLLBACK")
    print(
        f"PASS: exact archived originals, {summary['distinct_weeks']} weeks, "
        f"{summary['retained_source_vintages']} vintage rows, duplicate replay and rollback"
    )
    print("PASS: baseline drift rejected; no provider requests or hosted DB connection")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", required=True)
    parser.add_argument("--private-directory", type=Path, required=True)
    parser.add_argument("--scope-version", type=int, choices=(5, 6), default=5)
    args = parser.parse_args()
    run(args.container, args.private_directory, args.scope_version)
