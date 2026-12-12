"""Upgrade the populated Bronze relation through protected exact-main CD."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.bronze_scope_v5_release import (
    PACKAGE,
    TARGET,
    candidate_digest,
    make_forward,
    validate_evidence,
)
from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.release_packages import unwrap_evidence
from scripts.shared_bronze_release import CATALOG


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
            raise ValueError("Bronze scope v5 candidate drift")
        forward = make_forward(commit)
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            exact_main(commit)
            psql(env, forward.removesuffix("COMMIT;\n") + "ROLLBACK;\n")
            exact_main(commit)
            write_started = True
            psql(env, forward)
            if psql(env, "SET search_path=pg_catalog;\n" + CATALOG + ";") != TARGET:
                raise ValueError("Bronze scope v5 committed catalog drift")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: Bronze v5 outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: Bronze v5 protected preflight or rollback rehearsal")
        return 1
    print("DDL VERIFIED: Bronze v5, original evidence unchanged; no source activation")
    return 0
