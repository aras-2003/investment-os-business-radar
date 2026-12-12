"""Protected forward-only core release. No worker routing or scheduler activation."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import dependency_guard, exact_private_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.release_packages import unwrap_evidence
from scripts.shared_finalizer_release import PACKAGE, prepare, validate_evidence


def main():
    write_started = False
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE or protection_main(["--approved"]) != 0:
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        private = evidence["private_commit"]
        exact_private_main(private)
        forward, verify = prepare(private)
        guard = dependency_guard(evidence["dependencies"])
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            if (
                psql(env, "SELECT current_user='postgres' AND current_database()='postgres';")
                != "t"
            ):
                raise ValueError("Unexpected database role")
            psql(env, "BEGIN READ ONLY;\n" + guard + "ROLLBACK;")
            exact_main(commit)
            exact_private_main(private)
            write_started = True
            # The pinned forward script already locks affected tables and verifies history.
            # Recheck dependencies and postconditions before the same transaction commits.
            psql(env, "BEGIN;\n" + guard + forward + verify + guard + "COMMIT;")
            psql(env, "BEGIN READ ONLY;\n" + verify + guard + "ROLLBACK;")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: Shared Finalizer outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: Shared Finalizer protected preflight failed (details redacted)")
        return 1
    print(f"DDL VERIFIED: Shared Finalizer core {commit}, candidate {candidate}")
    print("Worker routing unchanged; separate activation release required")
    return 0
