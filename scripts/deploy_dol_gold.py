"""Run historical DOL Gold only through owner-approved exact-main protected CD."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.dol_gold_release import (
    PACKAGE,
    SETTINGS,
    SIGNATURE,
    candidate_digest,
    make_forward,
    make_readback,
    validate_evidence,
)
from scripts.release_packages import unwrap_evidence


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
            raise ValueError("DOL Gold candidate drift")
        args = tuple(
            item for key, field in SETTINGS.items() for item in ("-v", f"{key}={evidence[field]}")
        )
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            exact_main(commit)
            psql(env, make_forward(commit, rollback=True), *args)
            if psql(env, f"SELECT to_regprocedure('{SIGNATURE}') IS NULL;") != "t":
                raise ValueError("DOL Gold rollback residue")
            exact_main(commit)
            write_started = True
            psql(env, make_forward(commit), *args)
            psql(env, make_readback(commit), *args)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: DOL Gold outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: DOL Gold protected preflight or rollback rehearsal")
        return 1
    print("DOL GOLD VERIFIED: 105 dates, 101 values, noncanonical historical context only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
