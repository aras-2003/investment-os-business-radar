"""Run Treasury Gold/report context only via the owner-approved protected main workflow."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.release_packages import unwrap_evidence
from scripts.treasury_gold_release import (
    PACKAGE,
    SETTINGS,
    candidate_digest,
    make_forward,
    make_readback,
    validate_evidence,
)


def main():
    write_started = False
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE or protection_main(["--approved"]):
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        if candidate_digest(commit) != candidate:
            raise ValueError("Treasury Gold/report context candidate drift")
        args = tuple(
            item for key, field in SETTINGS.items() for item in ("-v", f"{key}={evidence[field]}")
        )
        forward = make_forward(commit)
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
            psql(env, make_readback(commit), *args)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, IndexError):
        if write_started:
            print(
                "BLOCKED: Treasury Gold/report context outcome requires reconciliation; do not retry"
            )
        else:
            print("BLOCKED: Treasury Gold/report context protected preflight or rollback rehearsal")
        return 1
    print(f"INSTALLED: Treasury Gold/report context noncanonical evidence, {commit}, {candidate}")
    print("No report producer integration")
    print("No scheduler, source permissions or canonical publication changes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
