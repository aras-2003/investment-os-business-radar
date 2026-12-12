"""Authoritative GitHub protection and approval checks for scoped NBP CD."""

import argparse
import json
import os
import subprocess

from scripts.release_evidence import JOBS, api
from scripts.verify_nbp_cutover import verify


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


def check_rules(rules, rulesets):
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
    if not rulesets or any(
        row["enforcement"] != "active" or row.get("bypass_actors") != [] for row in rulesets
    ):
        raise ValueError("main ruleset bypass or state")


def check_approval(reviews, owner, commit, candidate):
    expected = f"NBP {commit} {candidate}"
    matching = [
        row
        for row in reviews
        if row.get("state") == "approved"
        and row.get("user", {}).get("login") == owner
        and any(env.get("name") == "production" for env in row.get("environments", []))
        and row.get("comment", "").strip() == expected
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


def verify_protection(repo):
    owner = repo.split("/")[0]
    env = json.loads(api(repo, "environments/production"))
    branches = json.loads(api(repo, "environments/production/deployment-branch-policies"))
    check_environment(env, branches, owner)
    rules = json.loads(api(repo, "rules/branches/main"))
    ids = {row["ruleset_id"] for row in rules}
    rulesets = [json.loads(api(repo, f"rulesets/{number}")) for number in sorted(ids)]
    check_rules(rules, rulesets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved", action="store_true")
    args = parser.parse_args()
    try:
        repo = os.environ["GITHUB_REPOSITORY"]
        commit = os.environ["GITHUB_SHA"]
        if (
            os.environ["GITHUB_REF"] != "refs/heads/main"
            or os.environ["GITHUB_EVENT_NAME"] != "workflow_dispatch"
            or os.environ["GITHUB_ACTOR"] != repo.split("/")[0]
            or os.environ["GITHUB_RUN_ATTEMPT"] != "1"
        ):
            raise ValueError("invalid run origin")
        exact_main(commit)
        verify_protection(repo)
        candidate = verify(repo, commit, os.environ["CI_RUN_ID"])
        if candidate != os.environ["CANDIDATE_SHA256"]:
            raise ValueError("candidate digest mismatch")
        if args.approved:
            reviews = json.loads(api(repo, f"actions/runs/{os.environ['GITHUB_RUN_ID']}/approvals"))
            check_approval(reviews, repo.split("/")[0], commit, candidate)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print("BLOCKED: NBP protected CD evidence failed (details redacted)")
        return 1
    print("PASS: main, protection and immutable candidate evidence")
    if args.approved:
        print("PASS: exact owner environment approval")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
