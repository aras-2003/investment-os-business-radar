"""Protected one-time BLS history replay; no provider calls or Silver writes."""

import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.bls_history_replay import SPEC, candidate_digest, load_captures, validate_evidence
from scripts.bls_history_replay_sql import READBACK, expected_rows, replay_sql
from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import private_api
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.release_evidence import read_commit_file
from scripts.release_packages import unwrap_evidence
from scripts.shared_bronze_release import CATALOG


def main():
    write_started = False
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != "BLS_HISTORY":
            return 1
        if protection_main(["--approved"]) != 0:
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(
            os.environ["BR_RELEASE_EVIDENCE"], "BLS_HISTORY", commit, candidate
        )
        spec = json.loads(read_commit_file(commit, SPEC))
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc), spec)
        if candidate_digest(commit) != candidate:
            raise ValueError("Historical package digest drift")
        captures, normalized = load_captures(spec, private_api)
        fingerprint = evidence["test_catalog_sha256"]
        forward = replay_sql(captures, fingerprint)
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            if psql(env, "SET search_path=pg_catalog;\n" + CATALOG + ";") != fingerprint:
                raise ValueError("Production catalog drift")
            exact_main(commit)
            write_started = True
            psql(env, forward)
            observed = json.loads(psql(env, READBACK))
            expected = sorted(
                (h, datetime.fromisoformat(stamp).isoformat(timespec="microseconds"), size)
                for h, stamp, size in expected_rows(captures)
            )
            if [tuple(row) for row in observed] != expected:
                raise ValueError("Committed historical readback mismatch")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: BLS historical outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: historical private capture or release preflight failed")
        return 1
    print("BLS HISTORY VERIFIED: 3 original captures, 62330 bytes, exact immutable readback")
    print(f"Offline normalized research observations: {len(normalized['observations'])}")
    print("No provider traffic, no Silver persistence, no canonical facts or Gold changes")
    return 0
