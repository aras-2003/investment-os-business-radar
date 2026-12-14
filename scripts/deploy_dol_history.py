"""Candidate protected DOL history executor. Inactive until P07 CD admission."""

import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import private_api
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.dol_history_release import readback_sql, render, validate_readback
from scripts.dol_history_release_inputs import (
    BASE,
    SILVER,
    candidate_digest,
    load_private,
    validate_evidence,
)
from scripts.dol_history_variant import validate_variant
from scripts.release_evidence import digest, read_commit_file
from scripts.release_packages import unwrap_evidence
from scripts.shared_bronze_release import CATALOG


def main():
    write_started = False
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != "DOL_HISTORY":
            return 1
        if protection_main(["--approved"]) != 0:
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(
            os.environ["BR_RELEASE_EVIDENCE"], "DOL_HISTORY", commit, candidate
        )
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        if candidate_digest(commit) != candidate:
            raise ValueError("DOL_HISTORY_PACKAGE_DRIFT")
        validate_variant(commit)
        captures, manifest = load_private(private_api)
        args = (
            read_commit_file(commit, BASE),
            read_commit_file(commit, SILVER),
            captures,
            manifest,
            evidence["prod_baseline_catalog_sha256"],
            evidence["live_tick_sha256"],
            evidence["target_catalog_sha256"],
        )
        rollback = render(*args)
        forward = render(*args, commit=True)
        if (
            digest(rollback.encode()) != evidence["rollback_sql_sha256"]
            or digest(forward.encode()) != evidence["forward_sql_sha256"]
        ):
            raise ValueError("DOL_HISTORY_RENDERED_ARTIFACT_DRIFT")
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            if psql(env, "SET search_path=pg_catalog;\n" + CATALOG + ";") != args[4]:
                raise ValueError("DOL_HISTORY_PRODUCTION_CATALOG_DRIFT")
            exact_main(commit)
            psql(env, rollback)
            exact_main(commit)
            write_started = True
            psql(env, forward)
            observed = json.loads(psql(env, "SET search_path=pg_catalog;\n" + readback_sql()))
            validate_readback(observed, args[6])
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: DOL history outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: DOL history protected preflight or rollback rehearsal failed")
        return 1
    print("DOL HISTORY VERIFIED: 2 immutable PDFs, 108 research rows, 103 weeks")
    print("No provider traffic, no ETFIQ admission, no canonical or Gold writes")
    return 0
