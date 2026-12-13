"""Protected one-shot Treasury smoke; never enable recurring ingestion."""

import os
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.release_packages import unwrap_evidence
from scripts.treasury_smoke_candidate import (
    execution_id,
    make_dispatch,
    make_finalize,
    make_readback,
    terminal_status,
    validate_readback,
)
from scripts.treasury_smoke_release import PACKAGE, candidate_digest, validate_evidence

POLL_COUNT = 31
POLL_SECONDS = 5
POLL_BUDGET = 150


def run_smoke(commit, execute, check_main, *, sleep=time.sleep, clock=time.monotonic):
    dispatch = make_dispatch(commit)
    check_main(commit)
    execute(dispatch.removesuffix("COMMIT;\n") + "ROLLBACK;\n")
    check_main(commit)
    # A connection error here may mean the transaction committed. Never retry dispatch.
    ident = execution_id(execute(dispatch))
    bound = ("-v", f"execution_id={ident}")
    deadline = clock() + POLL_BUDGET
    for _ in range(POLL_COUNT):
        if clock() > deadline:
            break
        check_main(commit)
        if clock() > deadline:
            break
        state = terminal_status(execute(make_finalize(), *bound))
        if state == "SUCCEEDED":
            return validate_readback(execute(make_readback(), *bound), ident)
        if state == "FAILED":
            raise ValueError("Treasury smoke terminal failure")
        if clock() >= deadline:
            break
        sleep(min(POLL_SECONDS, max(0, deadline - clock())))
    raise ValueError("Treasury smoke finalizer budget exhausted")


def main():
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE or protection_main(["--approved"]):
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        if candidate_digest(commit) != candidate:
            raise ValueError("Treasury smoke candidate drift")
        args = (
            "-v",
            f"expected_bronze={evidence['bronze_catalog_sha256']}",
            "-v",
            f"expected_core={evidence['core_catalog_sha256']}",
            "-v",
            f"expected_legacy={evidence['legacy_catalog_sha256']}",
            "-v",
            f"project_ref={evidence['project_ref']}",
        )
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)

            def execute(sql, *bound):
                return psql(env, sql, *args, *bound)

            run_smoke(commit, execute, exact_main)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, IndexError):
        print("BLOCKED: Treasury smoke outcome requires reconciliation; do not retry")
        return 1
    print(f"SMOKE VERIFIED: Treasury terminal success, {commit}, candidate {candidate}")
    print("Treasury route remains disabled; shared scheduler and NBP preserved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
