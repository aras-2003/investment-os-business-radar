"""Read-only qualification for future packages; never executes private SQL."""

import base64
import hashlib
import json
import os
import re
import subprocess

from scripts.check_package_cd_protection import exact_main, verify_protection
from scripts.deploy_bls_cutover import PUBLIC, exact_private_main, private_api
from scripts.release_evidence import SHA, verify_main
from scripts.resolve_package_release import resolve_ci_run

CANDIDATES = {
    "DOL": "dol",
    "TREASURY": "treasury",
    "SHARED_FINALIZER": "shared-finalizer",
    "BEA": "bea",
    "FED": "fed",
    "CENSUS": "census",
    "ETFIQ": "etfiq",
    "SEC_STAGE": "sec-stage",
    "SEC_RUNTIME_STAGE": "sec-runtime-stage",
    "EODHD_STAGE": "eodhd-stage",
    "P07_DISPATCH_GLOBAL_MANIFEST": "p07-dispatch-global-manifest",
    "P07_SOURCE_LOCAL_BUSY": "p07-source-local-busy",
    "P05_TREASURY_HOLIDAY": "p05-treasury-holiday",
}
FILES = ("forward.sql", "rollback.sql", "verification.sql", "test-evidence.json")
HEX = re.compile(r"[0-9a-f]{64}")
MAX_BYTES = 512 * 1024


def check_origin(env):
    commit = env["GITHUB_SHA"]
    package = env["BR_RELEASE_PACKAGE"]
    if (
        env["GITHUB_REPOSITORY"] != PUBLIC
        or env["GITHUB_REF"] != "refs/heads/main"
        or env["GITHUB_EVENT_NAME"] != "workflow_dispatch"
        or env["GITHUB_ACTOR"] != PUBLIC.split("/")[0]
        or env["GITHUB_RUN_ATTEMPT"] != "1"
        or env["BR_RELEASE_MODE"] != "preflight"
        or package not in CANDIDATES
        or package
        in {
            "TREASURY",
            "DOL",
            "P07_DISPATCH_GLOBAL_MANIFEST",
            "P07_SOURCE_LOCAL_BUSY",
            "P05_TREASURY_HOLIDAY",
        }
        or not SHA.fullmatch(commit)
    ):
        raise ValueError("invalid candidate preflight origin")
    return commit, package


def read_file(package, private, filename, fetch=private_api):
    if package not in CANDIDATES or not SHA.fullmatch(private):
        raise ValueError("invalid package identity")
    if filename not in (*FILES, "manifest.json"):
        raise ValueError("invalid package filename")
    version = (
        "staging-v1"
        if package in {"SEC_STAGE", "SEC_RUNTIME_STAGE", "EODHD_STAGE"}
        else "candidate-v1"
    )
    path = f"releases/packages/{CANDIDATES[package]}/{version}/{filename}"
    row = fetch(f"contents/{path}?ref={private}")
    if (
        row.get("type") != "file"
        or row.get("path") != path
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= MAX_BYTES
        or not isinstance(row.get("content"), str)
        or len(row["content"]) > 2 * MAX_BYTES
    ):
        raise ValueError("invalid private artifact")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("private artifact size mismatch")
    return raw


def verify_candidate(package, private, read=read_file):
    manifest_bytes = read(package, private, "manifest.json")
    manifest = json.loads(manifest_bytes)
    expected_scope = {
        "SEC_STAGE": "SEC_DISABLED_SCHEMA_STAGE_CANDIDATE_V1",
        "SEC_RUNTIME_STAGE": "SEC_DISABLED_RUNTIME_STAGE_CANDIDATE_V1",
        "EODHD_STAGE": "EODHD_DISABLED_SCHEMA_STAGE_CANDIDATE_V1",
        "P07_DISPATCH_GLOBAL_MANIFEST": "CATALOG_REHEARSED_CANDIDATE",
        "P07_SOURCE_LOCAL_BUSY": "CATALOG_REHEARSED_CANDIDATE",
        "P05_TREASURY_HOLIDAY": "CATALOG_REHEARSED_CANDIDATE",
    }.get(package, "TEST_REHEARSED_CANDIDATE")
    if (
        not isinstance(manifest, dict)
        or set(manifest) != {"schema_version", "package", "scope", "files"}
        or type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
        or manifest["package"] != package
        or manifest["scope"] != expected_scope
        or not isinstance(manifest["files"], dict)
        or set(manifest["files"]) != set(FILES)
    ):
        raise ValueError("invalid candidate manifest")
    for filename in FILES:
        expected = manifest["files"][filename]
        if not isinstance(expected, str) or not HEX.fullmatch(expected):
            raise ValueError("invalid artifact hash")
        raw = read(package, private, filename)
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("private artifact digest mismatch")
    return hashlib.sha256(manifest_bytes).hexdigest()


def main():
    stage = "RUN_ORIGIN"
    try:
        commit, package = check_origin(os.environ)
        stage = "PUBLIC_MAIN"
        exact_main(commit)
        stage = "PUBLIC_PROTECTION"
        verify_protection(PUBLIC)
        stage = "PUBLIC_CI"
        verify_main(PUBLIC, commit, resolve_ci_run(PUBLIC, commit))
        stage = "PRIVATE_MAIN"
        private = private_api("branches/main")["commit"]["sha"]
        exact_private_main(private)
        stage = "PRIVATE_CANDIDATE_MANIFEST_OR_DIGEST"
        if package == "EODHD_STAGE":
            from scripts.eodhd_stage_private import load_plan

            stage = "EODHD_EXACT_EXECUTION_INPUT_IDENTITY"
            plan, _qualification = load_plan(commit, private)
            candidate = plan.candidate
        else:
            candidate = verify_candidate(package, private)
        stage = "MAIN_DRIFT"
        exact_main(commit)
        exact_private_main(private)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print(f"BLOCKED: CANDIDATE_PREFLIGHT_{stage} (details redacted)")
        return 1
    if package == "EODHD_STAGE":
        from scripts.eodhd_stage_identity import MARKER

        print(f"PASS: {MARKER}")
    else:
        print(f"PASS: {package} immutable private candidate artifact integrity")
    print(f"Public main: {commit}")
    print(f"Private main: {private}")
    label = "Candidate input SHA256" if package == "EODHD_STAGE" else "Manifest SHA256"
    print(f"{label}: {candidate}")
    print("PREFLIGHT ONLY: separate release review and deployment approval required")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
