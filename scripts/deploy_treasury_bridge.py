"""Protected installation of the pinned narrow bridge, no activation."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.release_packages import unwrap_evidence
from scripts.treasury_bridge_release import (
    PACKAGE,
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
            raise ValueError("Treasury bridge candidate drift")
        forward = make_forward(commit)
        args = (
            "-v",
            f"expected_bronze={evidence['bronze_catalog_sha256']}",
            "-v",
            f"expected_core={evidence['core_catalog_sha256']}",
            "-v",
            f"expected_legacy={evidence['legacy_catalog_sha256']}",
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
            psql(env, make_readback(), *args)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: Treasury bridge outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: Treasury bridge protected preflight or rollback rehearsal failed")
        return 1
    print(f"DDL VERIFIED: Treasury disabled claim bridge {commit}, candidate {candidate}")
    print("No route, scheduler activation, secret or legacy grant changes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
