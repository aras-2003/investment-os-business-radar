"""Resolve exact protected P01 preflight metadata, never private data."""

import json
import re

from scripts.bls_release_identity import MAX_LOG_BYTES, WORKFLOW, preflight_api
from scripts.release_evidence import RUN_ID, SHA

PACKAGE = "EODHD_STAGE"
JOBS = {
    "candidate-private-preflight": "success",
    "bls-private-preflight": "skipped",
    "verify": "skipped",
    "deploy-package": "skipped",
    "reject-unadmitted-mode": "skipped",
}
MARKER = "EODHD_STAGE private execution input integrity"


def valid_run(run, repo, commit):
    return (
        SHA.fullmatch(commit)
        and RUN_ID.fullmatch(str(run.get("id")))
        and run.get("head_sha") == commit
        and run.get("head_branch") == "main"
        and run.get("event") == "workflow_dispatch"
        and run.get("path") == WORKFLOW
        and run.get("display_title") == f"{PACKAGE} preflight"
        and run.get("repository", {}).get("full_name") == repo
        and run.get("head_repository", {}).get("full_name") == repo
        and run.get("actor", {}).get("login") == repo.split("/")[0]
        and run.get("run_attempt") == 1
        and run.get("status") == "completed"
        and run.get("conclusion") == "success"
    )


def parse_identity(raw, commit):
    if not 0 < len(raw) <= MAX_LOG_BYTES:
        raise ValueError("Invalid P01 preflight log size")
    lines = raw.decode("utf-8").splitlines()
    prefix = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+Z "

    def field(name, pattern):
        values = [
            m.group(1)
            for line in lines
            if (m := re.fullmatch(prefix + re.escape(name) + pattern, line))
        ]
        if len(values) != 1:
            raise ValueError("Missing or ambiguous P01 preflight identity")
        return values[0]

    if field("Public main: ", r"([0-9a-f]{40})") != commit:
        raise ValueError("P01 preflight commit mismatch")
    field("PASS: ", f"({re.escape(MARKER)})")
    return field("Private main: ", r"([0-9a-f]{40})"), field(
        "Candidate input SHA256: ", r"([0-9a-f]{64})"
    )


def verify_preflight(repo, commit, run_id, fetch=preflight_api):
    if not SHA.fullmatch(commit) or not RUN_ID.fullmatch(run_id):
        raise ValueError("Invalid P01 preflight request")
    run = json.loads(fetch(repo, f"actions/runs/{run_id}"))
    if not valid_run(run, repo, commit) or str(run["id"]) != run_id:
        raise ValueError("Invalid P01 preflight provenance")
    inventory = json.loads(fetch(repo, f"actions/runs/{run_id}/attempts/1/jobs?per_page=100"))
    rows = inventory["jobs"]
    if (
        inventory["total_count"] != len(JOBS)
        or len(rows) != len(JOBS)
        or {row.get("name") for row in rows} != set(JOBS)
        or any(
            row.get("head_sha") != commit
            or str(row.get("run_id")) != run_id
            or row.get("run_attempt") != 1
            or row.get("status") != "completed"
            or row.get("conclusion") != JOBS[row["name"]]
            for row in rows
        )
    ):
        raise ValueError("Invalid P01 preflight job inventory")
    job = next(row for row in rows if row["name"] == "candidate-private-preflight")
    job_id = str(job["id"])
    if not RUN_ID.fullmatch(job_id):
        raise ValueError("Invalid P01 job ID")
    return parse_identity(fetch(repo, f"actions/jobs/{job_id}/logs"), commit)


def resolve_preflight(repo, commit, fetch=preflight_api):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid P01 main")
    rows = json.loads(
        fetch(
            repo,
            "actions/workflows/package-production.yml/runs?"
            f"head_sha={commit}&event=workflow_dispatch&branch=main&status=success&per_page=100",
        )
    )["workflow_runs"]
    matches = [row for row in rows if valid_run(row, repo, commit)]
    if not matches:
        raise ValueError("P01_PREFLIGHT_REQUIRED_FOR_CURRENT_MAIN")
    run_id = str(max(matches, key=lambda row: int(row["id"]))["id"])
    private, candidate = verify_preflight(repo, commit, run_id, fetch)
    return private, candidate, run_id
