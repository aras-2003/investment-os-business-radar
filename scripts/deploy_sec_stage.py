"""Protected SEC schema stage; no activation, no automatic corrective execution."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import exact_private_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.release_packages import unwrap_evidence
from scripts.sec_stage_release import PACKAGE, prepare_rehearsal, validate_evidence

STATUS = "SEC_SCHEMA_STAGE_DISABLED"


def execute(env, plan, commit, before_commit, run=psql):
    exact_main(commit)
    exact_private_main(plan.private_commit)
    if run(env, plan.rehearsal()) != STATUS:
        raise ValueError("SEC rollback rehearsal receipt missing")
    print("PASS: SEC rollback-only target rehearsal; schema verified, source disabled")
    exact_main(commit)
    exact_private_main(plan.private_commit)
    before_commit()
    if run(env, plan.body + "COMMIT;\n") != STATUS:
        raise ValueError("SEC forward receipt missing")
    if run(env, plan.readback) != STATUS:
        raise ValueError("SEC independent readback missing")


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
        private = evidence["private_commit"]
        exact_private_main(private)
        plan = prepare_rehearsal(private)
        if plan.manifest_sha256 != candidate:
            raise ValueError("SEC exact artifact identity mismatch")
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            execute(env, plan, commit, before_commit)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: SEC staging outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: SEC protected preflight or rollback-only rehearsal failed")
        return 1
    print(f"SEC SCHEMA INSTALLED DISABLED: exact main {commit}, candidate {candidate}")
    print("Transport hold retained; existing routing and scheduler unchanged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
