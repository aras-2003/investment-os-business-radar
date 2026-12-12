"""Resolve authoritative main CI and package identity without manual hashes."""

import json
import os
import re
import subprocess
from pathlib import Path

from scripts.build_nbp_cutover import make_candidate
from scripts.release_evidence import RUN_ID, SHA, api, digest
from scripts.release_packages import require_package


def select_run(rows, repo, commit):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid commit")
    matches = [
        row
        for row in rows
        if row.get("head_sha") == commit
        and row.get("head_branch") == "main"
        and row.get("event") == "push"
        and row.get("status") == "completed"
        and row.get("conclusion") == "success"
        and row.get("path") == ".github/workflows/architecture-ci.yml"
        and row.get("repository", {}).get("full_name") == repo
        and row.get("head_repository", {}).get("full_name") == repo
        and RUN_ID.fullmatch(str(row.get("id")))
    ]
    if not matches:
        raise ValueError("No successful exact-main CI")
    return str(max(matches, key=lambda row: int(row["id"]))["id"])


def resolve_ci_run(repo, commit):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid commit")
    rows = json.loads(
        api(
            repo,
            f"actions/workflows/architecture-ci.yml/runs?head_sha={commit}"
            "&event=push&branch=main&status=success&per_page=100",
        )
    )["workflow_runs"]
    return select_run(rows, repo, commit)


def resolve(repo, commit, package, private, requested):
    require_package(package)
    run_id = resolve_ci_run(repo, commit)
    if package == "NBP":
        if private or requested:
            raise ValueError("NBP identity is resolved automatically")
        candidate = digest(make_candidate(commit))
    else:
        if not SHA.fullmatch(private) or not re.fullmatch(r"[0-9a-f]{64}", requested):
            raise ValueError("Private package candidate required")
        candidate = requested
    return run_id, candidate


def main():
    try:
        if os.environ.get("BR_RELEASE_MODE", "verify") not in {"verify", "deploy"}:
            raise ValueError("unsupported public verification mode")
        run_id, candidate = resolve(
            os.environ["GITHUB_REPOSITORY"],
            os.environ["GITHUB_SHA"],
            os.environ["BR_RELEASE_PACKAGE"],
            os.environ.get("PRIVATE_SHA", ""),
            os.environ.get("REQUESTED_CANDIDATE", ""),
        )
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write(f"ci_run_id={run_id}\ncandidate_sha256={candidate}\n")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print("BLOCKED: RELEASE_IDENTITY_OR_EXACT_MAIN_CI_NOT_READY")
        return 1
    print(f"Resolved CI {run_id}, candidate SHA256 {candidate}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
