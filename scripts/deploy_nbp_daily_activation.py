"""Activate NBP only through exact-main protected production CD."""

import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_managed_egress_scope import assess_scope
from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.nbp_daily_activation_candidate import SETTINGS, make_candidate
from scripts.nbp_daily_activation_release import (
    PACKAGE,
    READBACK,
    candidate_digest,
    make_forward,
    validate_evidence,
    validate_readback,
)
from scripts.release_evidence import read_commit_file
from scripts.release_packages import unwrap_evidence


def verify_egress(env, evidence, commit):
    catalog_sql = read_commit_file(commit, "tests/fixtures/managed_egress_catalog.sql").decode()
    catalog = json.loads(psql(env, "BEGIN READ ONLY;\n" + catalog_sql + "\nROLLBACK;"))
    status, _ = assess_scope(
        catalog,
        evidence["managed_egress"],
        family="NBP_FX_DAILY",
        target_ref=evidence["project_ref"],
        commit=commit,
        now=datetime.now(timezone.utc),
    )
    if status != "READY_FOR_SCOPED_REVIEW":
        raise ValueError("NBP daily managed egress not qualified")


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
            raise ValueError("NBP activation candidate drift")
        args = tuple(item for key in SETTINGS for item in ("-v", f"{key}={evidence[key]}"))
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            exact_main(commit)
            verify_egress(env, evidence, commit)
            psql(env, make_candidate(commit), *args)
            exact_main(commit)
            verify_egress(env, evidence, commit)
            write_started = True
            psql(env, make_forward(commit), *args)
            validate_readback(json.loads(psql(env, READBACK)), evidence)
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
    ):
        if write_started:
            print("BLOCKED: NBP activation outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: NBP activation protected preflight or rollback rehearsal")
        return 1
    print("ACTIVATED: six NBP currencies, one shared scheduler, existing archive preserved")
    print("First real publication and canonical report acceptance still pending")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
