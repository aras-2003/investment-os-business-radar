"""Protected P07 source-local isolation deployment."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import exact_private_main
from scripts.deploy_nbp_cutover import database_env
from scripts.deploy_p07_dispatch_global_manifest import execute
from scripts.p07_source_local_busy_release import (
    PACKAGE,
    candidate_digest,
    prepare,
    validate_evidence,
)
from scripts.release_packages import unwrap_evidence

ERRORS = (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError)


def main():
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE or protection_main(["--approved"]):
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        if candidate_digest(commit) != candidate:
            raise ValueError("P07 candidate drift")
        private = evidence["private_commit"]
        exact_private_main(private)
        prepared = prepare(private)
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            execute(database_env(evidence, cert), prepared, commit, private)
    except ERRORS:
        print("BLOCKED: P07 source-local isolation failed; reconcile; no automatic retry")
        return 1
    print("PASS: P07 source-local isolation forward/rollback, scoped commit and readback")
    print("No replay, source call or schedule change; natural-cycle acceptance pending")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
