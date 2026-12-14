"""Owner-approved disabled ETFIQ staging only; never execute the corrective artifact."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import exact_private_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.etfiq_stage_release import PACKAGE, candidate_digest, prepare, validate_evidence
from scripts.release_packages import unwrap_evidence


def execute(env, body, readback, commit, private, before_commit, run=psql):
    exact_main(commit)
    exact_private_main(private)
    run(env, body + "ROLLBACK;\n")
    print("PASS: rollback-only production rehearsal; disabled reservation and unchanged cron")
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
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE or protection_main(["--approved"]):
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        if candidate_digest(commit) != candidate:
            raise ValueError("ETFIQ public source drift")
        private = evidence["private_commit"]
        exact_private_main(private)
        body, readback = prepare(private)
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            execute(env, body, readback, commit, private, before_commit)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: ETFIQ staging outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: ETFIQ protected preflight or rollback-only rehearsal failed")
        return 1
    print(f"ETFIQ INSTALLED DISABLED: exact main {commit}, candidate {candidate}")
    print(
        "Reservation disabled; existing price dispatcher, receipt routing and scheduler unchanged"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
