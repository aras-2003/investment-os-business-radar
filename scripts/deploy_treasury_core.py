"""Protected forward-only Treasury core; no route, worker or cron activation."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.release_evidence import digest
from scripts.release_packages import unwrap_evidence
from scripts.treasury_core_candidate import VERIFY, make_forward
from scripts.treasury_core_release import PACKAGE, validate_evidence


def main():
    write_started = False
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE or protection_main(["--approved"]) != 0:
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        forward = make_forward(commit)
        if digest(forward.encode()) != candidate:
            raise ValueError("Treasury candidate digest drift")
        expected = evidence["test_catalog_sha256"]
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            exact_main(commit)
            write_started = True
            psql(env, forward, "-v", f"expected_bronze={expected}")
            # Independently recheck committed state. No route exists; tick fails closed.
            readback = (
                "BEGIN READ ONLY;\nSET LOCAL search_path=pg_catalog;\n"
                "SELECT set_config('br.release.expected_bronze', :'expected_bronze', true);\n"
                + VERIFY
                + "ROLLBACK;\n"
            )
            psql(env, readback, "-v", f"expected_bronze={expected}")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: Treasury outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: Treasury protected release preflight failed")
        return 1
    print(f"DDL VERIFIED: Treasury disabled core {commit}, candidate {candidate}")
    print("Worker, route and scheduler unchanged; separate activation release required")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
