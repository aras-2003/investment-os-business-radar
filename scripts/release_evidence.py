"""Bind TEST-only migration bytes to CI evidence and verify exact main-run provenance."""

import argparse
import hashlib
import io
import json
import re
import subprocess
import zipfile

from scripts.write_ci_summary import GATES

SHA = re.compile(r"[0-9a-f]{40}")
RUN_ID = re.compile(r"[1-9][0-9]*")
JOBS = {
    "bootstrap-policy",
    "quality-matrix",
    "sql-static",
    "secret-history",
    "workflow-lint",
    "readability",
    "postgres-integration",
    "quality-summary",
}
LEDGER = "architecture/migrations.json"
MAX_BYTES = 8 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_commit_file(commit, path):
    return subprocess.check_output(["git", "show", f"{commit}:{path}"])


def valid_bundle_scope(entry):
    path = entry["path"]
    if re.fullmatch(r"business-radar/(bronze|silver|gold)/[a-zA-Z0-9_./-]+\.sql", path):
        return True
    from scripts.check_bronze_schema import (
        CONTROL_ETFIQ_PROFILE,
        CONTROL_PAIR_PROFILE,
        CONTROL_PROFILE,
        CONTROL_SINGLE_PROFILE,
        EODHD_TERMINAL_GUARD_PROFILE,
        ETFIQ_TERMINAL_GUARD_PROFILE,
        RETRIEVAL_EVENT_PROFILE,
        schema_profile_valid,
    )
    from scripts.check_control_claim import claim_profile_valid
    from scripts.check_control_runtime import runtime_profile_valid

    contract = entry.get("contract", {})
    control_schema = contract.get("test_profile") in {
        CONTROL_PROFILE,
        CONTROL_PAIR_PROFILE,
        CONTROL_SINGLE_PROFILE,
    } and schema_profile_valid(contract)
    etfiq_schema = {
        CONTROL_ETFIQ_PROFILE: (
            "business-radar/control-plane/audit/execution_schema_v4.sql",
            "C.SHARED.EXECUTION.001",
        ),
        ETFIQ_TERMINAL_GUARD_PROFILE: (
            "business-radar/control-plane/audit/etfiq_terminal_guard_v1.sql",
            "C.ETFIQ.GUARD.001",
        ),
    }.get(contract.get("test_profile"))
    if etfiq_schema:
        return (
            (path, entry.get("process_id")) == etfiq_schema
            and contract.get("source") == path
            and contract.get("id") == entry.get("process_id")
            and schema_profile_valid(contract)
        )
    if contract.get("test_profile") == EODHD_TERMINAL_GUARD_PROFILE:
        return (
            path == "business-radar/control-plane/audit/eodhd_terminal_guard_v1.sql"
            and contract.get("source") == path
            and contract.get("id") == entry.get("process_id") == "C.EODHD.GUARD.001"
            and schema_profile_valid(contract)
        )
    if contract.get("test_profile") == RETRIEVAL_EVENT_PROFILE:
        return (
            path == "business-radar/control-plane/audit/retrieval_event_schema_v1.sql"
            and contract.get("source") == path
            and contract.get("id") == entry.get("process_id") == "C.SHARED.RETRIEVAL.001"
            and schema_profile_valid(contract)
        )
    return (
        bool(re.fullmatch(r"business-radar/control-plane/[a-zA-Z0-9_./-]+\.sql", path))
        and contract.get("layer") == "control-plane"
        and contract.get("id") == entry.get("process_id")
        and bool(re.fullmatch(r"C\.[A-Z0-9_]+\.[A-Z0-9_]+\.[0-9]+", contract.get("id", "")))
        and contract.get("source") == path
        and (
            control_schema
            or claim_profile_valid(contract)
            or runtime_profile_valid(contract)
            or (
                contract.get("test_profile") == "pure_plpgsql_v1"
                and contract.get("type") == "PLAN"
                and contract.get("class") == "atomic"
                and contract.get("status") == "PILOT_NOT_CONNECTED"
                and contract.get("side_effects") == []
                and contract.get("depends_on") == []
            )
        )
    )


def make_bundle(commit, read_file=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid bundle commit")
    ledger = read_file(commit, LEDGER)
    parsed = json.loads(ledger)
    if parsed.get("scope") != "PUBLIC_TEST_REHEARSAL_ONLY":
        raise ValueError("Unqualified bundle scope")
    entries = parsed.get("migrations")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Empty migration ledger")
    content = {LEDGER: ledger}
    for entry in entries:
        path = entry["path"]
        if (
            entry["status"] != "TEST_ONLY"
            or not valid_bundle_scope(entry)
            or any(part in {"", ".", ".."} for part in path.split("/"))
            or path in content
        ):
            raise ValueError("Invalid bundle path or status")
        source = read_file(commit, path)
        if digest(source) != entry["sha256"]:
            raise ValueError("Migration digest mismatch")
        content[path] = source
    if sum(map(len, content.values())) > MAX_BYTES:
        raise ValueError("Bundle exceeds bootstrap size limit")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as archive:
        for path, data in sorted(content.items()):
            info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return stream.getvalue()


def validate_run(run, jobs, artifacts, repo, commit, run_id):
    if not SHA.fullmatch(commit) or not RUN_ID.fullmatch(run_id):
        raise ValueError("Invalid requested identity")
    if (
        str(run.get("id")) != run_id
        or run.get("head_sha") != commit
        or run.get("head_branch") != "main"
        or run.get("event") != "push"
        or run.get("status") != "completed"
        or run.get("conclusion") != "success"
        or run.get("path") != ".github/workflows/architecture-ci.yml"
        or run.get("repository", {}).get("full_name") != repo
        or run.get("head_repository", {}).get("full_name") != repo
        or type(run.get("run_attempt")) is not int
        or run["run_attempt"] < 1
    ):
        raise ValueError("Not a successful exact-main push CI run")
    attempt = run["run_attempt"]
    rows = jobs.get("jobs", [])
    if (
        jobs.get("total_count") != len(rows)
        or len(rows) != len(JOBS)
        or {row.get("name") for row in rows} != JOBS
        or any(
            row.get("status") != "completed"
            or row.get("conclusion") != "success"
            or row.get("head_sha") != commit
            or str(row.get("run_id")) != run_id
            or row.get("run_attempt") != attempt
            for row in rows
        )
    ):
        raise ValueError("Missing or failed exact-attempt CI jobs")
    rows = artifacts.get("artifacts", [])
    if artifacts.get("total_count") != len(rows):
        raise ValueError("Incomplete artifact inventory")
    matches = [row for row in rows if row.get("name") == f"quality-evidence-{run_id}-{attempt}"]
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous CI evidence artifact")
    artifact = matches[0]
    sha = artifact.get("digest", "")
    if (
        artifact.get("expired") is not False
        or not re.fullmatch(r"sha256:[0-9a-f]{64}", sha or "")
        or type(artifact.get("id")) is not int
        or artifact["id"] < 1
        or type(artifact.get("size_in_bytes")) is not int
        or not 0 < artifact["size_in_bytes"] <= MAX_BYTES
        or str(artifact.get("workflow_run", {}).get("id")) != run_id
        or artifact.get("workflow_run", {}).get("head_sha") != commit
    ):
        raise ValueError("Invalid artifact provenance or digest")
    return artifact


def validate_archive(raw, artifact, commit, run_id, attempt, expected_bundle):
    if len(raw) > MAX_BYTES or digest(raw) != artifact["digest"].removeprefix("sha256:"):
        raise ValueError("Downloaded archive digest mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members = archive.infolist()
        names = {member.filename for member in members}
        if (
            len(members) != 3
            or names != {"quality-report.md", "quality-report.json", "test-candidate.zip"}
            or sum(member.file_size for member in members) > MAX_BYTES
        ):
            raise ValueError("Unexpected or oversized evidence archive")
        report = json.loads(archive.read("quality-report.json"))
        bundle = archive.read("test-candidate.zip")
    if (
        report.get("schema_version") != 2
        or report.get("scope") != "public_bootstrap_synthetic"
        or report.get("identity_valid") is not True
        or report.get("commits")
        != dict.fromkeys(("candidate_sha", "workflow_sha", "checkout_sha"), commit)
        or report.get("run_id") != run_id
        or report.get("run_attempt") != str(attempt)
        or report.get("event") != "push"
        or report.get("prerequisite_jobs") != {key: "success" for key, _, _ in GATES}
        or report.get("bootstrap_decision") != "PASS"
        or report.get("production_release") != "BLOCKED"
        or report.get("test_bundle_sha256") != digest(bundle)
        or bundle != expected_bundle
    ):
        raise ValueError("Evidence or TEST bundle does not match exact main commit")
    return digest(bundle)


def api(repo, suffix):
    return subprocess.check_output(["gh", "api", f"repos/{repo}/{suffix}"])


def verify_main(repo, commit, run_id):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Invalid repository")
    if not RUN_ID.fullmatch(run_id) or not SHA.fullmatch(commit):
        raise ValueError("Invalid requested identity")
    run = json.loads(api(repo, f"actions/runs/{run_id}"))
    attempt = run.get("run_attempt")
    if type(attempt) is not int or attempt < 1:
        raise ValueError("Invalid run attempt")
    jobs = json.loads(api(repo, f"actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100"))
    artifacts = json.loads(api(repo, f"actions/runs/{run_id}/artifacts?per_page=100"))
    artifact = validate_run(run, jobs, artifacts, repo, commit, run_id)
    raw = api(repo, f"actions/artifacts/{artifact['id']}/zip")
    bundle = make_bundle(commit)
    verified = validate_archive(raw, artifact, commit, run_id, attempt, bundle)
    print(f"PASS: exact-main synthetic CI and TEST bundle SHA256 {verified}")
    print("PRODUCTION BLOCKED: private release evidence and owner authorization still required")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    try:
        verify_main(args.repository, args.commit, args.run_id)
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
        zipfile.BadZipFile,
    ):
        print("BLOCKED: CI evidence verification failed (details redacted)")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
