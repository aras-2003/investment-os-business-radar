"""Protected rollback-only rehearsal of the legacy shared price job."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import exact_private_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.etfiq_recovery_rehearsal import (
    PACKAGE,
    candidate_digest,
    prepare,
    validate_evidence,
    validate_result,
)
from scripts.release_packages import unwrap_evidence


def execute(env, prepared, commit, private, run=psql):
    exact_main(commit)
    exact_private_main(private)
    try:
        run(env, prepared.inverse)
    finally:
        run(env, prepared.readback)
    exact_main(commit)
    exact_private_main(private)
    try:
        result = run(env, prepared.real_job)
    finally:
        # Independent session checks rollback even if timeout or proof failure occurs.
        run(env, prepared.readback)
    return validate_result(result)


def main():
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE or protection_main(["--approved"]):
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        if candidate_digest(commit) != candidate:
            raise ValueError("Recovery rehearsal public source drift")
        private = evidence["private_commit"]
        exact_private_main(private)
        prepared = prepare(private)
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            elapsed_ms = execute(env, prepared, commit, private)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print("BLOCKED: rehearsal failed; reconcile original incident state, no automatic retry")
        return 1
    print(f"PASS: rollback-only real shared job, {elapsed_ms} ms; independent readback PASS")
    print("NO PRODUCTION INSTALLATION; separate reviewed release required")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
