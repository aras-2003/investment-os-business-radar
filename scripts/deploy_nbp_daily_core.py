"""Execute only the reviewed disabled NBP daily core through protected exact-main CD."""

import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.nbp_daily_core_release import (
    PACKAGE,
    READBACK,
    candidate_digest,
    make_release,
    validate_evidence,
    validate_readback,
)
from scripts.release_packages import unwrap_evidence


def main():
    write_started = False
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE or protection_main(["--approved"]) != 0:
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        if candidate_digest(commit) != candidate:
            raise ValueError("NBP daily core candidate drift")
        forward = make_release(commit)
        args = (
            "-v",
            f"expected_baseline={evidence['baseline_catalog_sha256']}",
            "-v",
            f"expected_target={evidence['test_target_sha256']}",
            "-v",
            f"expected_legacy={evidence['legacy_functions_sha256']}",
        )
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            exact_main(commit)
            psql(env, forward.removesuffix("COMMIT;\n") + "ROLLBACK;\n", *args)
            exact_main(commit)
            write_started = True
            psql(env, forward, *args)
            validate_readback(json.loads(psql(env, READBACK)), evidence)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: NBP daily core outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: NBP daily core protected preflight or rollback rehearsal")
        return 1
    print("DDL VERIFIED: NBP daily core installed, existing data and legacy functions preserved")
    print("DISABLED: no route configuration, no source activation, no active shared scheduler")
    return 0
