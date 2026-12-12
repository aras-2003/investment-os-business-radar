"""Deploy one research-only Gold view via exact-main protected CD."""

import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.bls_gold_release import DDL, EXPECTED, SUMMARY, candidate_digest, render
from scripts.bls_gold_release import validate_evidence
from scripts.bls_history_replay import SPEC, load_captures
from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import private_api
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.release_evidence import read_commit_file
from scripts.release_packages import unwrap_evidence


def main():
    write_started = False
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != "BLS_GOLD":
            return 1
        if protection_main(["--approved"]) != 0:
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(
            os.environ["BR_RELEASE_EVIDENCE"], "BLS_GOLD", commit, candidate
        )
        spec = json.loads(read_commit_file(commit, SPEC))
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc), spec)
        if candidate_digest(commit) != candidate:
            raise ValueError("Gold candidate drift")
        _, normalized = load_captures(spec, private_api)
        template = read_commit_file(commit, DDL).decode()
        forward = render(
            template, normalized, evidence["test_catalog_sha256"], evidence["silver_catalog_sha256"]
        )
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            exact_main(commit)
            write_started = True
            psql(env, forward)
            if json.loads(psql(env, SUMMARY)) != EXPECTED:
                raise ValueError("Committed Gold summary mismatch")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: BLS Gold outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: BLS Gold protected preflight")
        return 1
    print("BLS GOLD VERIFIED: 1250 values, 42 explicit missing results; research only")
    return 0
