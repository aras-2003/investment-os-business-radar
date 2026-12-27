"""Protected global manifest release: no source calls, replay or schedule changes."""

import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import exact_private_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.p07_global_manifest_release import (
    PACKAGE,
    candidate_digest,
    prepare,
    validate_evidence,
)
from scripts.release_packages import unwrap_evidence

ERRORS = (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError)


def execute(env, prepared, commit, private, run=psql):
    exact_main(commit)
    exact_private_main(private)
    run(env, prepared.baseline)
    try:
        run(env, prepared.rehearsal)
    finally:
        run(env, prepared.baseline)
    exact_main(commit)
    exact_private_main(private)
    try:
        run(env, prepared.install)
    except ERRORS:
        # Never retry, auto-invert or assume COMMIT failed on transport loss.
        try:
            run(env, prepared.readback)
        except ERRORS:
            try:
                run(env, prepared.baseline)
            except ERRORS:
                print("BLOCKED: catalog state unknown; reconcile")
            else:
                print("BLOCKED: original catalog verified; no retry")
        else:
            print("BLOCKED: new catalog present, receipt missing; reconcile")
        raise
    run(env, prepared.readback)


def main():
    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE or protection_main(["--approved"]):
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        if candidate_digest(commit) != candidate:
            raise ValueError("P07 candidate drift")
        private = evidence["private_commit"]
        exact_private_main(private)
        prepared = prepare(private)
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            execute(database_env(evidence, cert), prepared, commit, private)
    except ERRORS:
        print("BLOCKED: P07 global manifest failed; reconcile; no automatic retry")
        return 1
    print("PASS: P07 global manifest forward/inverse rehearsal, scoped commit and readback")
    print(
        "No replay, source call or scheduler change; natural-cycle and Delivery acceptance pending"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
