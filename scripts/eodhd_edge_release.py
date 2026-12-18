"""Exact claim-only P01 Edge candidate; private source never enters public Git."""

import json
import re
import secrets
from datetime import datetime
from urllib.error import HTTPError

from scripts.eodhd_runtime_bridge import (
    BOUNDARY,
    BRIDGES,
    CRON,
    IDLE,
    MASKED_STAGE,
    PRESERVED,
    SCHEMA_FINGERPRINT,
    _block,
)
from scripts.eodhd_runtime_bridge_release import FINGERPRINT, canonical
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "EODHD_EDGE"
SCOPE = "EODHD_DISABLED_CLAIM_ONLY_EDGE_PRODUCTION_RELEASE_V1"
SLUG = "br-eodhd-worker-v1"
HEX = re.compile(r"[0-9a-f]{64}")
SOURCE = {
    "index.ts": "a6ae95d4f081775006da3e6329feb5f3e255c1ad629df731c7e6dd305c853a6d",
    "capture_response_v1.mjs": "9d0382c6f2354a0182401b440d6a7835f80b9ddf15c23c86e59ca2b3902e9369",
}
BRIDGE_RECEIPT = "bf2140f2786a7998faa73e11bb1b081c117c7c24a2e4430779acb1610462d8d7"
REVIEW = {
    "hosted_exact_source",
    "hosted_gateway_denial",
    "positive_sql_rollback",
    "production_boundary",
    "inactive_transport_only",
}
API = "https://api.supabase.com/v1/projects/"


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid Edge source commit")
    overlay = read(commit, "scripts/p01_qualify_claim_only_worker.mjs")
    if any(value.encode() not in overlay for value in SOURCE.values()):
        raise ValueError("Missing exact worker source pins")
    return digest(
        canonical({"commit": commit, "scope": SCOPE, "source": SOURCE, "overlay": digest(overlay)})
    )


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def source_files(evidence):
    files = evidence["source_files"]
    if not isinstance(files, dict) or set(files) != set(SOURCE):
        raise ValueError("Unexpected private source members")
    result = {}
    for name, pin in SOURCE.items():
        raw = files[name].encode()
        if not 0 < len(raw) <= 128 * 1024 or digest(raw) != pin:
            raise ValueError("Private worker source drift")
        result[name] = raw
    return result


def validate_evidence(e, commit, candidate, now):
    if (
        e["scope"] != SCOPE
        or e["commit"] != commit
        or not SHA.fullmatch(commit)
        or e["candidate_sha256"] != candidate
        or not HEX.fullmatch(candidate)
        or not re.fullmatch(r"[a-z0-9]{20}", e["project_ref"])
        or e["project_ref"] == e["test_project_ref"]
        or not re.fullmatch(r"[a-z0-9]{20}", e["test_project_ref"])
        or e["activation_allowed"] is not False
        or e["transport_hold"] is not True
        or e["stage_scope"] != "CLAIM_ONLY_EDGE"
        or digest(canonical(e["bridge_receipt"])) != BRIDGE_RECEIPT
        or e["test_gateway_status"] != "DENIAL_PASS"
        or e["test_sql_status"] != "POSITIVE_ROLLBACK_PASS"
        or any(
            not HEX.fullmatch(e[k])
            for k in (
                "cron_sha256",
                "masked_stage_sha256",
                "private_schema_sha256",
                "preserved_sha256",
            )
        )
    ):
        raise ValueError("Edge release identity or qualification")
    stamp = datetime.fromisoformat(e["reviewed_at"])
    reviews = e["reviews"]
    if (
        stamp.tzinfo is None
        or not 0 <= (now - stamp).total_seconds() <= 86400
        or not isinstance(reviews, dict)
        or set(reviews) != REVIEW
        or not all(isinstance(v, str) and v.strip() for v in reviews.values())
        or not isinstance(e["rulesets"], dict)
    ):
        raise ValueError("Edge review missing or stale")
    source_files(e)


def baseline(evidence):
    checks = [
        (FINGERPRINT, evidence["bridge_receipt"]["fingerprint"]),
        (CRON, evidence["cron_sha256"]),
        (MASKED_STAGE, evidence["masked_stage_sha256"]),
        (SCHEMA_FINGERPRINT, evidence["private_schema_sha256"]),
        (PRESERVED, evidence["preserved_sha256"]),
    ]
    if any(not HEX.fullmatch(value) for _, value in checks):
        raise ValueError("Invalid target fingerprint")
    guard = "IF " + " OR ".join(f"({sql}) IS DISTINCT FROM '{value}'" for sql, value in checks)
    guard += " THEN RAISE EXCEPTION 'P01_EDGE_BASELINE_DRIFT'; END IF;"
    return (
        "BEGIN READ ONLY;\n"
        + _block(IDLE + BOUNDARY + BRIDGES + guard)
        + "SELECT true; ROLLBACK;\n"
    )


def multipart(files):
    if set(files) != set(SOURCE) or any(digest(files[k]) != pin for k, pin in SOURCE.items()):
        raise ValueError("Unexpected source")
    boundary = "br-" + secrets.token_hex(24)
    if any(boundary.encode() in raw for raw in files.values()):
        raise ValueError("Multipart boundary collision")
    metadata = json.dumps(
        {"entrypoint_path": "index.ts", "name": SLUG, "verify_jwt": True, "static_patterns": []}
    )
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="metadata"\r\n\r\n{metadata}\r\n'.encode()
    ]
    for name, raw in sorted(files.items()):
        parts.extend(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n".encode(),
                raw,
                b"\r\n",
            )
        )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def metadata(row):
    if (
        row.get("slug") != SLUG
        or row.get("status") != "ACTIVE"
        or row.get("verify_jwt") is not True
        or type(row.get("version")) is not int
        or row["version"] != 1
        or not HEX.fullmatch(row.get("ezbr_sha256", ""))
    ):
        raise ValueError("Unexpected Edge metadata")
    return row["ezbr_sha256"]


def deploy(project, files, token, *, call, before_write):
    if not re.fullmatch(r"[a-z0-9]{20}", project) or not token.strip():
        raise ValueError("Invalid Edge target")
    endpoint = API + project + "/functions/"
    try:
        call(endpoint + SLUG, token=token)
    except HTTPError as error:
        if error.code != 404:
            raise
    else:
        raise ValueError("Existing worker: reconciliation required")
    data, content_type = multipart(files)
    before_write()
    status, row = call(
        endpoint + "deploy?slug=" + SLUG,
        method="POST",
        token=token,
        data=data,
        content_type=content_type,
    )
    if status != 201:
        raise ValueError("Unexpected Edge deploy status")
    fingerprint = metadata(row)
    status, actual = call(endpoint + SLUG, token=token)
    if status != 200 or metadata(actual) != fingerprint:
        raise ValueError("Edge metadata drift")
    try:
        call(
            f"https://{project}.supabase.co/functions/v1/{SLUG}",
            method="POST",
            data=b"{}",
            content_type="application/json",
        )
    except HTTPError as error:
        if error.code != 401:
            raise
    else:
        raise ValueError("Unsigned request not rejected")
    return fingerprint
