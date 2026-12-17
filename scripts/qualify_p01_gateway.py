"""Owner-run TEST-only JWT gateway qualification of a digest-bound private P01 worker."""

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError

API = "https://api.supabase.com/v1/projects/"
CANDIDATE_SHA256 = "b60555a9c7ed3bf6c2d63c9c0384321c3d41ce6467721a499060dd2a09c9de01"
HELPER_SHA256 = "9d0382c6f2354a0182401b440d6a7835f80b9ddf15c23c86e59ca2b3902e9369"
BASELINE_SHA256 = "b30da0cb926a2b5b69004c2215e410126961a3804cba7bc86fdf331b2a24f30a"
HARNESS_SHA256 = "2326c907e966607a8a9ca90faa0f4b990480b0662c1eeaa48b9d937524e60ae6"
PREFIX = b'import { Deno, fetch } from "./p01_eodhd_gateway_runtime.mjs";\n'
FILES = ("index.ts", "capture_response_v1.mjs", "p01_eodhd_gateway_runtime.mjs")
ROUTES = {"IUIT", "EMIM", "SWDA", "SMH", "WSML", "XDWT", "CLD", "DIG"}
DENIALS = {
    "owner",
    "bad_input",
    "bad_token",
    "denied",
    "wrong_symbol",
    "wrong_pair",
    "identity_denied",
    "bad_media",
    "bad_calendar",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def validate_jwt(jwt, project):
    """Only a TEST-project legacy anon JWT, never a service role or management key."""
    parts = jwt.split(".")
    if len(parts) != 3:
        raise ValueError("Expected project anon JWT")
    payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    if (
        not isinstance(payload, dict)
        or payload.get("role") != "anon"
        or payload.get("ref") != project
        or type(payload.get("exp")) is not int
        or payload["exp"] <= datetime.now(timezone.utc).timestamp()
    ):
        raise ValueError("Not a current TEST-project anon JWT")


def prepare(root, baseline):
    baseline = baseline.resolve(strict=True)
    if (
        baseline.is_relative_to(root)
        or not baseline.is_file()
        or not 0 < baseline.stat().st_size <= 128 * 1024
        or digest(baseline.read_bytes()) != BASELINE_SHA256
    ):
        raise ValueError("Private baseline path/digest mismatch")
    paths = [
        "scripts/p01_apply_eodhd_worker_patch.mjs",
        "architecture/P01-EODHD-WORKER-PATCH-DRAFT.json",
        "business-radar/bronze/market-data/eodhd/capture_response_v1.mjs",
        "tests/fixtures/p01_eodhd_gateway_runtime.mjs",
        "scripts/qualify_p01_gateway.py",
    ]
    subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", *paths],
        cwd=root,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--", *paths], cwd=root, check=True)
    runtime = (root / paths[3]).read_bytes()
    if digest(runtime) != HARNESS_SHA256:
        raise ValueError("Harness digest mismatch")
    with tempfile.TemporaryDirectory(prefix="br-p01-private-") as directory:
        out = Path(directory) / "candidate"
        subprocess.run(
            ["node", str(root / paths[0]), str(baseline), str(out)],
            cwd=root,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        candidate = (out / "index.ts").read_bytes()
        helper = (out / "capture_response_v1.mjs").read_bytes()
        if digest(candidate) != CANDIDATE_SHA256 or digest(helper) != HELPER_SHA256:
            raise ValueError("Candidate digest mismatch")
    # The candidate is exact after removing the single lexical fixture-import prefix.
    # No transport fallback exists in the fixture runtime.
    return {"index.ts": PREFIX + candidate, FILES[1]: helper, FILES[2]: runtime}


def multipart(files, slug):
    if set(files) != set(FILES) or any(not 0 < len(raw) <= 128 * 1024 for raw in files.values()):
        raise ValueError("Invalid fixture source inventory")
    boundary = "br-" + secrets.token_hex(24)
    if any(boundary.encode() in raw for raw in files.values()):
        raise ValueError("Multipart collision")
    metadata = json.dumps(
        {"entrypoint_path": "index.ts", "name": slug, "verify_jwt": True, "static_patterns": []}
    )
    parts = [
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="metadata"\r\n\r\n'
            f"{metadata}\r\n"
        ).encode()
    ]
    for name in FILES:
        parts.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                f'filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'
            ).encode()
        )
        parts.extend([files[name], b"\r\n"])
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def absent(call, url, access):
    try:
        call(url, token=access)
    except HTTPError as error:
        if error.code == 404:
            return
        raise
    raise ValueError("Temporary worker already exists or remains")


def identity(row, slug):
    if (
        row.get("slug") != slug
        or row.get("status") != "ACTIVE"
        or row.get("verify_jwt") is not True
        or row.get("version") != 1
        or not re.fullmatch(r"[a-f0-9]{64}", row.get("ezbr_sha256", ""))
        or not re.fullmatch(r"[a-f0-9-]{36}", row.get("id", ""))
    ):
        raise ValueError("Temporary metadata mismatch")
    return row["id"], row["ezbr_sha256"]


def verify_suite(row):
    pos, neg = row.get("positives", []), row.get("negatives", [])
    if (
        row.get("status") != "PASS"
        or row.get("scope") != "P01_SYNTHETIC_GATEWAY"
        or row.get("live_provider_requests") != 0
        or row.get("live_database_requests") != 0
        or len(pos) != 8
        or {item["ticker"] for item in pos} != ROUTES
        or len(neg) != 9
        or {item["case"] for item in neg} != DENIALS
        or any(
            item["outcome"] != "PASS"
            or item["provider_fixture_calls"] != 2
            or not 200 <= item["sessions"] <= 260
            for item in pos
        )
        or any(item["outcome"] != "BLOCKED" for item in neg)
    ):
        raise ValueError("Synthetic hosted runtime suite did not pass")
    return {
        "positive": len(pos),
        "negative": len(neg),
        "sessions": sum(item["sessions"] for item in pos),
    }


def test_gateway(call, gateway, jwt):
    payload = b'{"operation":"p01_fixture_suite"}'
    try:
        call(gateway, method="POST", data=payload, content_type="application/json")
    except HTTPError as error:
        if error.code != 401:
            raise
    else:
        raise ValueError("Unsigned request not rejected")
    status, row = call(
        gateway, method="POST", token=jwt, data=payload, content_type="application/json"
    )
    if status != 200:
        raise ValueError("Signed gateway request failed")
    return verify_suite(row)


def cleanup(call, url, access, slug, assigned):
    status, row = call(url, token=access)
    if status != 200 or identity(row, slug) != assigned:
        raise ValueError("Cleanup identity changed; manual reconciliation")
    status, _ = call(url, method="DELETE", token=access)
    if status not in {200, 204}:
        raise ValueError("Cleanup failed")
    absent(call, url, access)


def qualify(call, project, access, jwt, files, slug):
    if not re.fullmatch(r"[a-z0-9]{20}", project) or not re.fullmatch(
        r"br-p01-gateway-test-[a-f0-9]{16}", slug
    ):
        raise ValueError("Unrecognized TEST target or temporary slug")
    url = API + project + "/functions/" + slug
    gateway = "https://" + project + ".supabase.co/functions/v1/" + slug
    absent(call, url, access)
    data, content_type = multipart(files, slug)
    assigned = None
    try:
        status, row = call(
            API + project + "/functions/deploy?slug=" + slug,
            method="POST",
            token=access,
            data=data,
            content_type=content_type,
        )
        if status != 201:
            raise ValueError("Unexpected deployment status")
        assigned = identity(row, slug)
        status, actual = call(url, token=access)
        if status != 200 or identity(actual, slug) != assigned:
            raise ValueError("Deployment readback mismatch")
        result = test_gateway(call, gateway, jwt)
        return {**result, "bundle_sha256": assigned[1]}
    finally:
        # Never delete an unverified identity. An ambiguous deploy response requires
        # manual reconciliation using the printed random temporary slug (no retry).
        if assigned is not None:
            cleanup(call, url, access, slug, assigned)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_index_ts", type=Path)
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    slug = "br-p01-gateway-test-" + secrets.token_hex(8)
    stage = "LOCAL_SOURCE"
    try:
        from scripts.deploy_dol_edge import request
        from scripts.qualify_treasury_edge_api import (
            target_record,
            validate_target,
            verify_original,
        )

        project = os.environ["BR_TEST_PROJECT_REF"]
        access = os.environ["BR_TEST_EDGE_ACCESS_TOKEN"]
        jwt = os.environ["BR_TEST_ANON_JWT"]
        if not access.strip():
            raise ValueError("Missing TEST Management API credential")
        files = prepare(root, args.private_index_ts)
        stage = "PRIVATE_TEST_TARGET"
        record = target_record()
        # Reuse the already qualified private TEST target identity and original-worker
        # sentinel; no project identifier is embedded in the public script.
        validate_target(project, record)
        validate_jwt(jwt, project)
        verify_original(project, access, record, request)
        if args.preflight:
            print("PASS: exact source, TEST target, JWT shape and sentinel; no deploy")
            return 0
        print("Temporary TEST slug:", slug, flush=True)
        stage = "TEST_GATEWAY_AND_CLEANUP"
        result = qualify(request, project, access, jwt, files, slug)
        verify_original(project, access, record, request)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        print(f"BLOCKED: {stage}; {type(error).__name__}; inspect printed temporary slug, no retry")
        return 1
    print(
        json.dumps(
            {
                **result,
                "status": "PASS",
                "candidate_sha256": CANDIDATE_SHA256,
                "helper_sha256": HELPER_SHA256,
                "harness_sha256": digest(files[FILES[2]]),
                "unsigned_http_status": 401,
                "signed_http_status": 200,
                "temporary_worker_removed": True,
                "original_worker_unchanged": True,
                "live_provider_requests": 0,
                "live_database_requests": 0,
                "production_changes": False,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
