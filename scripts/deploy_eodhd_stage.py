"""Protected EODHD schema stage only, never activate transport or scheduler."""

import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import PUBLIC, exact_private_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.eodhd_stage_candidate import HEX
from scripts.eodhd_stage_executor import execute
from scripts.eodhd_stage_identity import PACKAGE
from scripts.eodhd_stage_private import load_plan
from scripts.release_evidence import RUN_ID, SHA
from scripts.release_packages import unwrap_evidence

SCOPE = "EODHD_DISABLED_SCHEMA_STAGE_PRODUCTION_RELEASE_V1"
REVIEWS = {
    "exact_source",
    "hosted_scope",
    "target_dependencies",
    "corrective",
    "inactive_route",
    "protected_preflight",
    "production_stage_admission",
}


def validate_evidence(e, commit, private, candidate, preflight, now):
    if (
        e["scope"] != SCOPE
        or not SHA.fullmatch(commit)
        or not SHA.fullmatch(private)
        or not HEX.fullmatch(candidate)
        or not RUN_ID.fullmatch(preflight)
        or e["commit"] != commit
        or e["private_commit"] != private
        or e["candidate_sha256"] != candidate
        or e["preflight_run_id"] != preflight
        or not HEX.fullmatch(e["qualification_sha256"])
        or not re.fullmatch(r"[a-z0-9]{20}", e["project_ref"])
        or e["activation_allowed"] is not False
        or e["transport_hold"] is not True
        or e["stage_scope"] != "SCHEMA_ONLY"
    ):
        raise ValueError("P01 release identity mismatch")
    stamp = datetime.fromisoformat(e["reviewed_at"])
    reviews = e["reviews"]
    if (
        stamp.tzinfo is None
        or not 0 <= (now - stamp).total_seconds() <= 86400
        or not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(e["rulesets"], dict)
    ):
        raise ValueError("P01 release review missing or stale")


def main():
    write_started = False

    def before_commit():
        nonlocal write_started
        write_started = True

    def authorize():
        if protection_main(["--approved"]):
            return False
        exact_private_main(private)
        validate_evidence(
            evidence, commit, private, candidate, preflight, datetime.now(timezone.utc)
        )
        return True

    try:
        if (
            os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE
            or os.environ.get("GITHUB_REPOSITORY") != PUBLIC
        ):
            return 1
        commit = os.environ["GITHUB_SHA"]
        private = os.environ["PRIVATE_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        preflight = os.environ["BLS_PREFLIGHT_RUN_ID"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        if authorize() is not True:
            return 1
        plan, qualification = load_plan(commit, private)
        if plan.candidate != candidate or evidence["qualification_sha256"] != qualification:
            raise ValueError("P01 exact private candidate mismatch")
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            if (
                psql(env, "SELECT current_user='postgres' AND current_database()='postgres';")
                != "t"
            ):
                raise ValueError("Unexpected target database role")
            _, receipt_digest = execute(
                plan,
                authorize=authorize,
                run=lambda sql: psql(env, sql),
                before_commit=before_commit,
            )
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print(
            "BLOCKED: P01 outcome requires reconciliation; no automatic retry"
            if write_started
            else "BLOCKED: P01 protected authorization or target rehearsal failed"
        )
        return 1
    print(f"EODHD SCHEMA INSTALLED DISABLED: exact main {commit}, candidate {candidate}")
    print(f"P01 COMMITTED READBACK SHA256: {receipt_digest}")
    print("Transport hold retained; no activation or scheduler change")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
