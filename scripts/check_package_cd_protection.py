"""Shared authoritative GitHub protection and exact package approval checks."""

import argparse
import json
import os
import re
import subprocess
import zipfile

from scripts.bls_release_identity import verify_preflight
from scripts.release_evidence import JOBS, api
from scripts.release_packages import require_package, unwrap_evidence, verify_artifact

PRIVATE_BOUND_PACKAGES = {"BLS", "EODHD_STAGE"}


def check_environment(environment, branches, owner):
    policy = environment["deployment_branch_policy"]
    if policy != {"protected_branches": False, "custom_branch_policies": True}:
        raise ValueError("production branch policy")
    rows = branches["branch_policies"]
    if branches["total_count"] != 1 or len(rows) != 1:
        raise ValueError("production branch count")
    if rows[0]["name"] != "main" or rows[0].get("type") != "branch":
        raise ValueError("production branch identity")
    reviewers = [
        rule for rule in environment["protection_rules"] if rule["type"] == "required_reviewers"
    ]
    if len(reviewers) != 1:
        raise ValueError("production reviewer rule")
    identities = [(row["type"], row["reviewer"]["login"]) for row in reviewers[0]["reviewers"]]
    if identities != [("User", owner)]:
        raise ValueError("production reviewer identity")


def check_rules(rules, rulesets, reviewed=None):
    required = {"pull_request", "required_status_checks", "non_fast_forward", "deletion"}
    if not required <= {row["type"] for row in rules}:
        raise ValueError("main rules incomplete")
    checks = [
        item["context"]
        for rule in rules
        if rule["type"] == "required_status_checks"
        for item in rule["parameters"]["required_status_checks"]
    ]
    if "quality-summary" not in checks or not set(checks) <= JOBS:
        raise ValueError("main CI requirements")
    if not rulesets or any(row["enforcement"] != "active" for row in rulesets):
        raise ValueError("main ruleset state")
    for row in rulesets:
        if "bypass_actors" in row:
            if row["bypass_actors"] != []:
                raise ValueError("main ruleset bypass")
        elif reviewed is not None:
            snapshot = reviewed.get(str(row["id"]), {})
            if (
                snapshot.get("updated_at") != row.get("updated_at")
                or not row.get("updated_at")
                or snapshot.get("bypass_actors") != []
                or not snapshot.get("evidence_ref")
            ):
                raise ValueError("main ruleset bypass not privately verified")


def check_approval(
    reviews, owner, commit, candidate, package="NBP", private="", *, bound_run=False
):
    require_package(package)
    if package in PRIVATE_BOUND_PACKAGES:
        if not re.fullmatch(r"[0-9a-f]{40}", private):
            raise ValueError("invalid private commit")
        expected = f"{package} {commit} {private} {candidate}"
    else:
        if private:
            raise ValueError("unexpected private commit")
        expected = f"{package} {commit} {candidate}"
    matching = [
        row
        for row in reviews
        if row.get("state") == "approved"
        and row.get("user", {}).get("login") == owner
        and any(env.get("name") == "production" for env in row.get("environments", []))
        and (bound_run or row.get("comment", "").strip() == expected)
    ]
    if len(matching) != 1:
        raise ValueError("missing exact owner approval")
    if any(
        row.get("state") == "rejected"
        and any(env.get("name") == "production" for env in row.get("environments", []))
        for row in reviews
    ):
        raise ValueError("rejected release")


def exact_main(commit):
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    remote = subprocess.check_output(
        ["git", "ls-remote", "--exit-code", "origin", "refs/heads/main"], text=True
    ).split()[0]
    if commit != actual or commit != remote:
        raise ValueError("main drift")


def verify_protection(repo, reviewed=None):
    owner = repo.split("/")[0]
    env = json.loads(api(repo, "environments/production"))
    branches = json.loads(api(repo, "environments/production/deployment-branch-policies"))
    check_environment(env, branches, owner)
    rules = json.loads(api(repo, "rules/branches/main"))
    ids = {row["ruleset_id"] for row in rules}
    rulesets = [json.loads(api(repo, f"rulesets/{number}")) for number in sorted(ids)]
    check_rules(rules, rulesets, reviewed)


def check_verified_job(run, jobs, repo, commit, run_id):
    """Approval is attached to the same immutable workflow run and verify job."""
    if (
        str(run.get("id")) != run_id
        or run.get("head_sha") != commit
        or run.get("head_branch") != "main"
        or run.get("event") != "workflow_dispatch"
        or run.get("path") != ".github/workflows/package-production.yml"
        or run.get("repository", {}).get("full_name") != repo
        or run.get("run_attempt") != 1
        or run.get("actor", {}).get("login") != repo.split("/")[0]
    ):
        raise ValueError("Unexpected approval run identity")
    rows = [job for job in jobs["jobs"] if job.get("name") == "verify"]
    if (
        len(rows) != 1
        or rows[0].get("head_sha") != commit
        or rows[0].get("status") != "completed"
        or rows[0].get("conclusion") != "success"
        or str(rows[0].get("run_id")) != run_id
        or rows[0].get("run_attempt") != 1
    ):
        raise ValueError("Missing same-run verification")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved", action="store_true")
    args = parser.parse_args(argv)
    stage = "RUN_ORIGIN"
    try:
        repo = os.environ["GITHUB_REPOSITORY"]
        commit = os.environ["GITHUB_SHA"]
        package = require_package(os.environ["BR_RELEASE_PACKAGE"])
        requested_digest = os.environ["CANDIDATE_SHA256"]
        private = os.environ.get("PRIVATE_SHA", "")
        if (
            os.environ["GITHUB_REF"] != "refs/heads/main"
            or os.environ["GITHUB_EVENT_NAME"] != "workflow_dispatch"
            or os.environ["GITHUB_ACTOR"] != repo.split("/")[0]
            or os.environ["GITHUB_RUN_ATTEMPT"] != "1"
            or not re.fullmatch(r"[0-9a-f]{64}", requested_digest)
            or (package in PRIVATE_BOUND_PACKAGES and not re.fullmatch(r"[0-9a-f]{40}", private))
            or (package not in PRIVATE_BOUND_PACKAGES and private != "")
        ):
            raise ValueError("invalid run origin")
        stage = "MAIN_DRIFT"
        exact_main(commit)
        stage = "PRIVATE_EVIDENCE"
        reviewed = None
        if args.approved:
            evidence = unwrap_evidence(
                os.environ["BR_RELEASE_EVIDENCE"], package, commit, requested_digest
            )
            if package in PRIVATE_BOUND_PACKAGES and evidence.get("private_commit") != private:
                raise ValueError("private release commit mismatch")
            reviewed = evidence["rulesets"]
            if not isinstance(reviewed, dict):
                raise ValueError("missing private ruleset review")
        stage = "PROTECTION"
        verify_protection(repo, reviewed)
        stage = "CI_OR_ARTIFACT"
        candidate = verify_artifact(package, repo, commit, os.environ["CI_RUN_ID"])
        if package in PRIVATE_BOUND_PACKAGES:
            if candidate is not None:
                raise ValueError("unexpected public-only verification result")
            stage = "PRIVATE_PREFLIGHT_IDENTITY"
            verifier = verify_preflight
            if package == "EODHD_STAGE":
                from scripts.eodhd_stage_identity import verify_preflight as verify_eodhd_preflight

                verifier = verify_eodhd_preflight
            verified = verifier(repo, commit, os.environ["BLS_PREFLIGHT_RUN_ID"])
            if verified != (private, requested_digest):
                raise ValueError("Preflight identity mismatch")
        elif candidate != requested_digest:
            raise ValueError("candidate digest mismatch")
        if args.approved:
            stage = "OWNER_APPROVAL"
            run_id = os.environ["GITHUB_RUN_ID"]
            reviews = json.loads(api(repo, f"actions/runs/{run_id}/approvals"))
            run = json.loads(api(repo, f"actions/runs/{run_id}"))
            jobs = json.loads(api(repo, f"actions/runs/{run_id}/attempts/1/jobs?per_page=100"))
            check_verified_job(run, jobs, repo, commit, run_id)
            if (
                package
                in {
                    "BLS",
                    "BRONZE",
                    "BRONZE_SCOPE_V5",
                    "BLS_HISTORY",
                    "BLS_SILVER",
                    "BLS_GOLD",
                    "SHARED_FINALIZER",
                    "TREASURY",
                    "SHARED_SCHEDULER",
                    "DOL_EDGE",
                    "DOL",
                    "DOL_HISTORY",
                    "DOL_GOLD",
                    "TREASURY_EDGE",
                    "TREASURY_BRIDGE",
                    "TREASURY_ROUTE",
                    "TREASURY_SMOKE",
                    "TREASURY_WARSAW_ACTIVATION",
                    "TREASURY_SILVER",
                    "TREASURY_GOLD",
                    "TREASURY_FINALIZER_V3",
                    "TREASURY_TICK_V5_ACTIVATION",
                    "TREASURY_H15",
                    "SHARED_TICK_V3",
                    "ETFIQ_STAGE",
                    "ETFIQ_RECOVERY_REHEARSAL",
                    "ETFIQ_RECOVERY_INSTALL",
                    "ETFIQ_DR04_PARSER",
                    "P07_ARCHIVE_FAULT_ISOLATION",
                    "P07_BLS_P0_LINEAGE",
                    "P07_DISPATCH_GLOBAL_MANIFEST",
                    "P07_SOURCE_LOCAL_BUSY",
                    "P05_TREASURY_HOLIDAY",
                    "ETFIQ_ACTIVATION",
                    "ETFIQ_STOP",
                    "ETFIQ_TEST_TRANSFER",
                    "ETFIQ_TEST_RESTORE",
                    "SEC_STAGE",
                    "SEC_RUNTIME_STAGE",
                    "EODHD_STAGE",
                    "EODHD_RUNTIME_BRIDGE",
                    "EODHD_EDGE",
                    "EODHD_DIRECT_SQL",
                    "EODHD_DIRECT_EDGE",
                    "EODHD_QUOTA_EDGE",
                    "EODHD_CUTOVER",
                    "NBP_HISTORY",
                    "NBP_DAILY_CORE",
                    "NBP_DAILY_ACTIVATION",
                    "BLS_CURRENT_ACTIVATION",
                }
                and run.get("display_title") != f"{package} deploy"
            ):
                raise ValueError("Unexpected deployment run")
            check_approval(
                reviews,
                repo.split("/")[0],
                commit,
                requested_digest,
                package,
                private,
                bound_run=True,
            )
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
        zipfile.BadZipFile,
    ):
        print(f"BLOCKED: {stage} (details redacted)")
        return 1
    if package in PRIVATE_BOUND_PACKAGES:
        print("PASS: public CI, protection and exact protected preflight identity")
    else:
        print("PASS: main, visible protection and immutable candidate evidence")
    if not args.approved:
        print("Private bypass review and owner approval still required")
    if args.approved:
        print("PASS: exact owner environment approval")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
