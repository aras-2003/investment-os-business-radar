"""Protected inactive direct worker replacement. No transport route activation."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_dol_edge import request
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.eodhd_quota_edge_release import (
    PACKAGE,
    SLUG,
    baseline,
    candidate_digest,
    deploy,
    source_files,
    validate_evidence,
)
from scripts.release_packages import unwrap_evidence


def main():
    stage = "IDENTITY"

    def checkpoint(name):
        nonlocal stage
        stage = name
        print(f"P01_QUOTA_EDGE_STAGE: {stage}", flush=True)

    def authorize():
        if protection_main(["--approved"]):
            raise ValueError("Protected authorization failed")
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))

    def guard():
        if psql(env, baseline(evidence)) != "t":
            raise ValueError("Inactive direct SQL baseline not confirmed")

    def before_write():
        authorize()
        guard()

    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE:
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        checkpoint("PROTECTED_EVIDENCE")
        authorize()
        checkpoint("CANDIDATE_DIGEST")
        if candidate_digest(commit) != candidate:
            raise ValueError("Candidate drift")
        checkpoint("SOURCE_FILES")
        files = source_files(evidence)
        with tempfile.TemporaryDirectory() as directory:
            checkpoint("DB_CREDENTIALS")
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            checkpoint("DB_BASELINE")
            guard()
            installed = deploy(
                evidence["project_ref"],
                files,
                os.environ["BR_PROD_EDGE_ACCESS_TOKEN"],
                evidence["previous_metadata"],
                call=request,
                before_write=before_write,
                checkpoint=checkpoint,
            )
            checkpoint("POST_DB_BASELINE")
            guard()
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print(f"BLOCKED: P01 quota Edge stage {stage}; reconcile before retry")
        return 1
    print(f"EODHD QUOTA EDGE INSTALLED DISABLED: {SLUG}, version 3, JWT enabled")
    print(f"EDGE BUNDLE SHA256: {installed['ezbr_sha256']}")
    print("Transport hold retained; no route, scheduler or provider calls")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
