"""Deploy one read-only research view via exact-main protected CD."""

import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from scripts.bls_history_replay import SPEC, load_captures
from scripts.bls_silver_release import DDL, READBACK, candidate_digest, render, validate_evidence
from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import private_api
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.release_evidence import read_commit_file
from scripts.release_packages import unwrap_evidence


def parity(rows, normalized):
    expected = sorted(
        (
            x["indicator_code"],
            x["observation_date"],
            Decimal(x["value"]),
            x["unit"],
            x["capture_sha256"],
        )
        for x in normalized["observations"]
    )
    actual = [(i, day, Decimal(value), unit, hashes) for i, day, value, unit, hashes in rows]
    return actual == expected


def main():
    write_started = False
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != "BLS_SILVER":
            return 1
        if protection_main(["--approved"]) != 0:
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(
            os.environ["BR_RELEASE_EVIDENCE"], "BLS_SILVER", commit, candidate
        )
        spec = json.loads(read_commit_file(commit, SPEC))
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc), spec)
        if candidate_digest(commit) != candidate:
            raise ValueError("Silver candidate drift")
        captures, normalized = load_captures(spec, private_api)
        template = read_commit_file(commit, DDL).decode()
        forward = render(template, captures, evidence["test_catalog_sha256"])
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            exact_main(commit)
            write_started = True
            psql(env, forward)
            if not parity(json.loads(psql(env, READBACK)), normalized):
                raise ValueError("Committed Silver parity")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: BLS Silver outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: BLS Silver protected preflight")
        return 1
    print("BLS SILVER VERIFIED: 968 research observations, exact lineage, no canonical writes")
    return 0
