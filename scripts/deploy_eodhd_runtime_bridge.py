"""Protected installation of EODHD claim bridge only; source remains inactive."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.eodhd_runtime_bridge_release import (
    PACKAGE,
    candidate_digest,
    execute,
    load_plan,
    validate_evidence,
)
from scripts.release_packages import unwrap_evidence


def main():
    write_started = False

    def before_commit():
        nonlocal write_started
        write_started = True

    def authorize():
        if protection_main(["--approved"]):
            return False
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        return True

    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE:
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        if authorize() is not True or candidate_digest(commit) != candidate:
            return 1
        plan = load_plan(evidence, commit)
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            if (
                psql(env, "SELECT current_user='postgres' AND current_database()='postgres';")
                != "t"
            ):
                raise ValueError("Unexpected target database")
            receipt = execute(
                plan,
                authorize=authorize,
                run=lambda sql: psql(env, sql),
                before_commit=before_commit,
            )
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print(
            "BLOCKED: P01 runtime outcome requires reconciliation; no automatic retry"
            if write_started
            else "BLOCKED: P01 runtime authorization or rehearsal failed"
        )
        return 1
    print(f"EODHD DISABLED RUNTIME BRIDGE INSTALLED: {commit}, candidate {candidate}")
    print(f"P01 RUNTIME COMMITTED READBACK SHA256: {receipt}")
    print("Transport hold retained; no activation, scheduler or provider calls")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
