"""Owner-run TEST-only API qualification of the exact Treasury source profile."""

import argparse
import base64
import json
import os
import subprocess
from datetime import datetime, timezone
from urllib.error import HTTPError

from scripts.deploy_bls_cutover import PRIVATE, private_api
from scripts.deploy_dol_edge import API, deploy, request, validate_metadata
from scripts.release_evidence import SHA
from scripts.treasury_edge_release import CANDIDATE_SHA256, SLUG, TEST_SLUG, prepare

TARGET = "releases/evidence/treasury/diagnostics/edge-api-test-target.json"


def target_record(fetch=private_api):
    repo = fetch("")
    branch = fetch("branches/release-evidence")
    revision = branch["commit"]["sha"]
    if (
        repo.get("full_name") != PRIVATE
        or repo.get("private") is not True
        or branch.get("name") != "release-evidence"
        or not SHA.fullmatch(revision)
    ):
        raise ValueError("Unexpected private target registry")
    row = fetch(f"contents/{TARGET}?ref={revision}")
    if (
        row.get("type") != "file"
        or row.get("path") != TARGET
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= 8192
    ):
        raise ValueError("Invalid TEST target record")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("TEST target record length")
    return json.loads(raw)


def validate_target(project, record):
    if (
        record["scope"] != "TREASURY_EDGE_TEST_TARGET_ONLY"
        or record["test_project_ref"] != project
        or record["candidate_sha256"] != CANDIDATE_SHA256
        or record["existing_worker_slug"] != SLUG
        or record["production_changes"] is not False
    ):
        raise ValueError("Not the qualified TEST target")


def verify_original(project, token, record, call):
    existing = API + project + "/functions/" + SLUG
    status, original = call(existing, token=token)
    if status != 200 or validate_metadata(original, SLUG) != record["existing_bundle_sha256"]:
        raise ValueError("Existing TEST worker changed")
    return existing


def preflight(commit, project, token, record, call=request, prepare_bundle=prepare):
    validate_target(project, record)
    prepare_bundle(commit)
    verify_original(project, token, record, call)
    try:
        call(API + project + "/functions/" + TEST_SLUG, token=token)
    except HTTPError as error:
        if error.code != 404:
            raise
    else:
        raise ValueError("Temporary worker already exists")


def qualify(commit, project, token, record, call=request, prepare_bundle=prepare):
    validate_target(project, record)
    bundle = prepare_bundle(commit)
    existing = verify_original(project, token, record, call)
    deployed = deploy(project, bundle, token, call, slug=TEST_SLUG)
    url = API + project + "/functions/" + TEST_SLUG
    status, actual = call(url, token=token)
    if status != 200 or validate_metadata(actual, TEST_SLUG) != deployed:
        raise ValueError("Temporary worker changed before cleanup")
    status, _ = call(url, method="DELETE", token=token)
    if status not in {200, 204}:
        raise ValueError("TEST cleanup failed")
    try:
        call(url, token=token)
    except HTTPError as error:
        if error.code != 404:
            raise
    else:
        raise ValueError("Temporary worker remains")
    status, after = call(existing, token=token)
    if status != 200 or validate_metadata(after, SLUG) != record["existing_bundle_sha256"]:
        raise ValueError("Original TEST worker changed")
    return deployed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true", help="Read-only diagnostics")
    args = parser.parse_args()
    required = ("BR_PRIVATE_READ_TOKEN", "BR_TEST_PROJECT_REF", "BR_TEST_EDGE_ACCESS_TOKEN")
    missing = [key for key in required if not os.environ.get(key, "").strip()]
    if missing:
        print("BLOCKED: ENVIRONMENT missing " + ", ".join(missing))
        return 1
    stage = "LOCAL_SOURCE"

    def traced(url, **kwargs):
        nonlocal stage
        method = kwargs.get("method", "GET")
        if "/functions/v1/" in url:
            target = "TEMPORARY_GATEWAY"
        elif "/deploy?" in url:
            target = "TEMPORARY_DEPLOY"
        elif url.endswith("/" + TEST_SLUG):
            target = "TEMPORARY_METADATA"
        else:
            target = "ORIGINAL_METADATA"
        stage = method + " " + target
        print(stage, flush=True)
        try:
            result = request(url, **kwargs)
        except HTTPError as error:
            print(f"HTTP {error.code}", flush=True)
            raise
        print(f"HTTP {result[0]}", flush=True)
        return result

    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        project = os.environ["BR_TEST_PROJECT_REF"]
        token = os.environ["BR_TEST_EDGE_ACCESS_TOKEN"]
        prepare(commit)
        stage = "PRIVATE_TARGET_REGISTRY"
        record = target_record()
        stage = "TEST_TARGET_IDENTITY"
        validate_target(project, record)
        if args.preflight:
            preflight(commit, project, token, record, traced)
            print("PASS: Treasury read-only preflight; no deployment attempted")
            return 0
        deployed = qualify(commit, project, token, record, traced)
    except HTTPError as error:
        print(f"BLOCKED: {stage}; HTTP {error.code}; no automatic retry")
        return 1
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        # Never print exception details: subprocess errors can contain credential-bearing commands.
        print(f"BLOCKED: {stage}; {type(error).__name__}; no automatic retry")
        return 1
    print(
        json.dumps(
            {
                "scope": "TREASURY_EDGE_MANAGEMENT_API_TEST",
                "status": "PASS",
                "candidate_sha256": CANDIDATE_SHA256,
                "bundle_sha256": deployed,
                "checked_at": datetime.now(timezone.utc).isoformat(),
                "jwt_required": True,
                "unsigned_http_status": 401,
                "temporary_worker_removed": True,
                "original_worker_unchanged": True,
                "production_changes": False,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
