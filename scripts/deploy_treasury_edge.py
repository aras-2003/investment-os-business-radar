"""Protected first Treasury Edge deployment; no bridge, route or scheduler activation."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_dol_edge import deploy
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.release_packages import unwrap_evidence
from scripts.treasury_edge_release import PACKAGE, SLUG, prepare, validate_evidence

BASELINE = """BEGIN READ ONLY;
SELECT current_user='postgres' AND current_database()='postgres'
    AND to_regprocedure('investment_os_internal.br_control_tick_v1()') IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1)
    AND NOT EXISTS (SELECT 1 FROM vault.secrets WHERE name='br_control_treasury_route_v1')
    AND to_regnamespace('br_worker_private') IS NULL
    AND to_regprocedure('public.br_worker_claim_treasury_v1(uuid,text)') IS NULL
    AND (SELECT count(*) FROM cron.job WHERE jobname='business-radar-control-plane'
        OR command LIKE '%br_control_tick_v1%')=1
    AND EXISTS (SELECT 1 FROM cron.job WHERE jobname='business-radar-control-plane'
        AND NOT active AND schedule='*/5 * * * *'
        AND command='SELECT investment_os_internal.br_control_tick_v1();'
        AND username='postgres' AND database='postgres');
ROLLBACK;
"""


def main():
    write_started = False

    def before_write():
        nonlocal write_started
        exact_main(commit)
        if psql(env, BASELINE) != "t":
            raise ValueError("Treasury transport-only baseline not confirmed")
        write_started = True

    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE or protection_main(["--approved"]):
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        project = evidence["project_ref"]
        token = os.environ["BR_PROD_EDGE_ACCESS_TOKEN"]
        bundle = prepare(commit)
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            deployed = deploy(project, bundle, token, before_write=before_write, slug=SLUG)
            if psql(env, BASELINE) != "t":
                raise ValueError("Treasury transport-only readback drift")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: Treasury Edge outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: Treasury Edge protected preflight failed")
        return 1
    print(f"EDGE VERIFIED: {SLUG}, version 1, JWT enabled, bundle {deployed}")
    print("No bridge, route, secret or scheduler activation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
