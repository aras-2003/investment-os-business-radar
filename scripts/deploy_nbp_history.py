"""One protected historical import. No scheduler, source activation, or Gold changes."""

import json
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import private_api
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.nbp_history_release import candidate_digest, load_captures, render, validate_evidence
from scripts.release_packages import unwrap_evidence
from scripts.shared_bronze_release import CATALOG

GUARD = """DO $guard$
BEGIN
    IF current_user <> 'postgres' OR current_database() <> 'postgres'
       OR pg_database_size(current_database()) > 450000000
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1
            WHERE source_profile LIKE 'NBP_FX_HISTORY_%') <> 0
       OR (SELECT count(*) FROM public.market_observations
            WHERE indicator_code LIKE 'DR_RAW_NBP_%'
              AND observation_date BETWEEN DATE '2024-12-12' AND DATE '2026-12-11') <> 7
       OR (SELECT count(*) FROM public.market_observations
            WHERE indicator_code='DR_RAW_NBP_USDPLN_MID'
              AND observation_date BETWEEN DATE '2024-12-12' AND DATE '2026-12-11'
              AND quality_status='VERIFIED') <> 7
       OR (SELECT count(*) FROM public.market_indicators
            WHERE indicator_code LIKE 'DR_RAW_NBP_%') <> 1
       OR (SELECT count(*) FROM public.market_source_candidates
            WHERE indicator_code LIKE 'DR_RAW_NBP_%') <> 1
    THEN RAISE EXCEPTION 'NBP_HISTORY_PROD_BASELINE'; END IF;
END
$guard$;
"""
VERIFY = """SELECT jsonb_build_object(
    'facts',count(*),
    'keys',count(DISTINCT (indicator_code,observation_date)),
    'currencies',count(DISTINCT indicator_code),
    'historical',count(*) FILTER (WHERE metadata->>'historical_only'='true'),
    'lineage',count(*) FILTER (
        WHERE metadata->>'historical_only'='true'
          AND published_at IS NULL
          AND metadata->>'point_in_time_certified'='false'
          AND EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_capture_v1 b
              WHERE b.capture_id=(o.metadata->>'api_capture_id')::uuid
                AND b.body_sha256=o.metadata->>'api_sha256')
          AND EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_capture_v1 b
              WHERE b.capture_id=(o.metadata->>'csv_capture_id')::uuid
                AND b.body_sha256=o.metadata->>'csv_sha256')),
    'verified',count(*) FILTER (WHERE quality_status='VERIFIED'),
    'captures',(SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1
        WHERE source_profile IN ('NBP_FX_HISTORY_API_V1','NBP_FX_HISTORY_CSV_V1')),
    'disabled',(SELECT count(*) FROM public.market_indicators
        WHERE indicator_code LIKE 'DR_RAW_NBP_%' AND NOT is_enabled),
    'unadmitted_sources',(SELECT count(*) FROM public.market_source_candidates
        WHERE indicator_code LIKE 'DR_RAW_NBP_%'
          AND provider='NBP official Table A API + annual CSV history'
          AND automation_status='NEEDS_VALIDATION'))
FROM public.market_observations o WHERE indicator_code LIKE 'DR_RAW_NBP_%'
  AND observation_date BETWEEN DATE '2024-12-12' AND DATE '2026-12-11';
"""
EXPECTED = {
    "facts": 3024,
    "keys": 3024,
    "currencies": 6,
    "historical": 3017,
    "lineage": 3017,
    "verified": 3024,
    "captures": 11,
    "disabled": 5,
    "unadmitted_sources": 6,
}
LOCK = """LOCK TABLE public.market_indicators, public.market_source_candidates,
    public.market_observations, investment_os_internal.br_bronze_capture_v1
    IN SHARE ROW EXCLUSIVE MODE;
"""
SNAPSHOT = """CREATE TEMP TABLE nbp_history_prior ON COMMIT DROP AS
SELECT * FROM public.market_observations WHERE indicator_code LIKE 'DR_RAW_NBP_%';
"""
POST = f"""DO $post$
BEGIN
    IF ({VERIFY.rstrip().removesuffix(";")}) IS DISTINCT FROM
        '{json.dumps(EXPECTED)}'::jsonb
       OR EXISTS (
           SELECT 1 FROM nbp_history_prior p
           LEFT JOIN public.market_observations o USING(observation_id)
           WHERE to_jsonb(p) IS DISTINCT FROM to_jsonb(o)
       )
       OR pg_database_size(current_database()) > 500000000
    THEN RAISE EXCEPTION 'NBP_HISTORY_POSTCONDITION'; END IF;
END
$post$;
"""


def forward_sql(forward, catalog_sha):
    if not re.fullmatch(r"[0-9a-f]{64}", catalog_sha):
        raise ValueError("Invalid catalog digest")
    catalog_guard = (
        f"DO $catalog$ BEGIN IF ({CATALOG}) IS DISTINCT FROM '{catalog_sha}' "
        "THEN RAISE EXCEPTION 'NBP_HISTORY_CATALOG_DRIFT'; END IF; END $catalog$;\n"
    )
    return (
        "BEGIN;\nSET LOCAL search_path=pg_catalog,pg_temp;\n"
        + LOCK
        + catalog_guard
        + GUARD
        + SNAPSHOT
        + forward
        + POST
        + "COMMIT;\n"
    )


def main():
    write_started = False
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != "NBP_HISTORY":
            return 1
        if protection_main(["--approved"]) != 0:
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(
            os.environ["BR_RELEASE_EVIDENCE"], "NBP_HISTORY", commit, candidate
        )
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        if candidate_digest(commit) != candidate:
            raise ValueError("Historical candidate digest")
        records, payload = load_captures(evidence["capture_commit"], private_api)
        forward = render(commit, records, payload)
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            if (
                psql(env, "SET search_path=pg_catalog;\n" + CATALOG + ";")
                != evidence["bronze_catalog_sha256"]
            ):
                raise ValueError("Historical Bronze catalog drift")
            exact_main(commit)
            write_started = True
            psql(env, forward_sql(forward, evidence["bronze_catalog_sha256"]))
            if json.loads(psql(env, VERIFY)) != EXPECTED:
                raise ValueError("Historical readback mismatch")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: NBP history outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: NBP history protected preflight (details redacted)")
        return 1
    print("DATA VERIFIED: NBP history 3024 facts, 3017 new, 7 existing preserved, 11 captures")
    print("Historical only; daily currency activation and Gold/PIT admission unchanged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
