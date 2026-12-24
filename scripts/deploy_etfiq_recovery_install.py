"""Protected atomic installation and incident recovery; never retries or activates."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import exact_private_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.etfiq_recovery_install import PACKAGE, candidate_digest, prepare, validate_evidence
from scripts.etfiq_recovery_rehearsal import validate_result
from scripts.release_packages import unwrap_evidence


def execute(env, prepared, commit, private, run=psql):
    exact_main(commit)
    exact_private_main(private)
    # No write until the baseline is independently confirmed.
    run(env, prepared.baseline)
    exact_main(commit)
    exact_private_main(private)
    try:
        result = run(env, prepared.install)
        elapsed_ms = validate_result(result)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        # A lost connection at COMMIT is ambiguous. Never retry or auto-invert.
        try:
            run(env, prepared.postcommit)
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
            try:
                run(env, prepared.baseline)
            except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
                print("BLOCKED: commit state unknown; manual reconciliation required")
            else:
                print("BLOCKED: original baseline verified; no automatic retry")
        else:
            print("BLOCKED: committed state verified but transaction receipt missing; reconcile")
        raise
    run(env, prepared.postcommit)
    return elapsed_ms


def main():
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE or protection_main(["--approved"]):
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        if candidate_digest(commit) != candidate:
            raise ValueError("Install public source drift")
        private = evidence["private_commit"]
        exact_private_main(private)
        prepared = prepare(private)
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            elapsed_ms = execute(database_env(evidence, cert), prepared, commit, private)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print("BLOCKED: installation or readback failed; reconcile state, no automatic retry")
        return 1
    print(f"PASS: atomic recovery committed, {elapsed_ms} ms; independent readback PASS")
    print("NO activation, scheduler change or additional HTTP; failed receipts preserved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
