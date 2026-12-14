"""Exact-owner-approved ETFIQ activation or separately approved safe stop."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import exact_private_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.etfiq_activation_release import (
    ACTIVATION,
    STOP,
    candidate_digest,
    prepare,
    validate_evidence,
)
from scripts.release_packages import unwrap_evidence


def execute(env, body, readback, commit, private, before_commit, run=psql):
    exact_main(commit)
    exact_private_main(private)
    run(env, body + "ROLLBACK;\n")
    print("PASS: rollback-only rehearsal, existing consumers and unchanged cron")
    exact_main(commit)
    exact_private_main(private)
    before_commit()
    run(env, body + "COMMIT;\n")
    run(env, readback)


def main():
    write_started = False

    def before_commit():
        nonlocal write_started
        write_started = True

    try:
        package = os.environ.get("BR_RELEASE_PACKAGE")
        if package not in {ACTIVATION, STOP} or protection_main(["--approved"]):
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], package, commit, candidate)
        validate_evidence(evidence, package, commit, candidate, datetime.now(timezone.utc))
        if candidate_digest(commit) != candidate:
            raise ValueError("ETFIQ public source drift")
        private = evidence["private_commit"]
        exact_private_main(private)
        body, readback = prepare(private, package, evidence)
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            execute(database_env(evidence, cert), body, readback, commit, private, before_commit)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: ETFIQ outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: ETFIQ protected preflight or rollback-only rehearsal failed")
        return 1
    print(f"ETFIQ {package} verified: exact main {commit}, candidate {candidate}")
    print("Existing scheduler unchanged; natural production acceptance remains separate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
