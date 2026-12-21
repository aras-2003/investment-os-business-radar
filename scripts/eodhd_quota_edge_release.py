"""Protected inactive worker update with the standard-account quota guard."""

import json
import re
import secrets
from datetime import datetime
from urllib.error import HTTPError

from scripts.eodhd_direct_edge_release import SOURCE as OLD_SOURCE
from scripts.eodhd_direct_edge_release import baseline as baseline
from scripts.eodhd_edge_release import API, SLUG
from scripts.eodhd_runtime_bridge_release import canonical
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "EODHD_QUOTA_EDGE"
SCOPE = "EODHD_DISABLED_QUOTA_EDGE_PRODUCTION_RELEASE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
SOURCE = {
    "index.ts": "80e49e1241680c56ce39fbb56f5a6e3a642da18ec94570a45bcf89b065e0b064",
    "capture_response_v1.mjs": OLD_SOURCE["capture_response_v1.mjs"],
}
REVIEWS = {"exact_source", "hosted_inverse", "sql_installed", "inactive_only", "jwt"}


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid source commit")
    overlay = read(commit, "scripts/eodhd_provider_quota_candidate.mjs")
    helper = read(commit, "scripts/eodhd_provider_quota_guard.ts")
    tests = read(commit, "tests/fixtures/eodhd_provider_quota_test.mjs")
    note = read(commit, "architecture/P01-EODHD-IUIT-CUTOVER-QUALIFICATION.md")
    if any(v.encode() not in overlay for v in OLD_SOURCE.values()) or (
        SOURCE["index.ts"].encode() not in note
    ):
        raise ValueError("Quota worker source pins missing")
    return digest(
        canonical(
            {
                "commit": commit,
                "scope": SCOPE,
                "source": SOURCE,
                "predecessor": OLD_SOURCE,
                "overlay": digest(overlay),
                "helper": digest(helper),
                "tests": digest(tests),
                "qualification": digest(note),
            }
        )
    )


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def source_files(evidence):
    files = evidence["source_files"]
    if not isinstance(files, dict) or set(files) != set(SOURCE):
        raise ValueError("Invalid worker members")
    result = {k: v.encode() for k, v in files.items()}
    if any(not 0 < len(raw) <= 128 * 1024 or digest(raw) != SOURCE[k] for k, raw in result.items()):
        raise ValueError("Direct worker source drift")
    return result


def metadata(row, version):
    if not isinstance(row, dict):
        raise ValueError("Unexpected Edge metadata")
    if (
        row.get("slug") != SLUG
        or row.get("status") != "ACTIVE"
        or row.get("verify_jwt") is not True
        or type(row.get("version")) is not int
        or row["version"] != version
        or not re.fullmatch(r"[a-f0-9-]{36}", row.get("id", ""))
        or not HEX.fullmatch(row.get("ezbr_sha256", ""))
        or ("source_sha256" in row and not HEX.fullmatch(row["source_sha256"]))
    ):
        raise ValueError("Unexpected Edge metadata")
    value = {k: row[k] for k in ("id", "version", "ezbr_sha256")}
    if "source_sha256" in row:
        value["source_sha256"] = row["source_sha256"]
    return value


def same_predecessor(row, expected):
    observed = metadata(row, 2)
    if any(observed[k] != expected[k] for k in ("id", "version", "ezbr_sha256")):
        return False
    # The bundle digest is the exact pinned predecessor. Some management
    # responses omit the separate source checksum; reject any conflicting value.
    return (
        "source_sha256" not in observed
        or "source_sha256" not in expected
        or observed["source_sha256"] == expected["source_sha256"]
    )


def validate_evidence(e, commit, candidate, now):
    if (
        e["scope"] != SCOPE
        or e["commit"] != commit
        or not SHA.fullmatch(commit)
        or e["candidate_sha256"] != candidate
        or not HEX.fullmatch(candidate)
        or not re.fullmatch(r"[a-z0-9]{20}", e["project_ref"])
        or not re.fullmatch(r"[a-z0-9]{20}", e["test_project_ref"])
        or e["project_ref"] == e["test_project_ref"]
        or e["activation_allowed"] is not False
        or e["transport_hold"] is not True
        or e["test_status"] != "EXACT_HOSTED_INVERSE_PASS"
        or e.get("hosted_evidence_commit") != "ca011951d465e12e9069c769851feb4aa02ef3ca"
        or not HEX.fullmatch(e["baseline_sha256"])
        or not HEX.fullmatch(e["sql_receipt_sha256"])
    ):
        raise ValueError("Direct worker evidence identity")
    old = e["previous_metadata"]
    metadata(old, 2)
    source_files(e)
    stamp = datetime.fromisoformat(e["reviewed_at"])
    reviews = e["reviews"]
    if (
        stamp.tzinfo is None
        or not 0 <= (now - stamp).total_seconds() <= 86400
        or not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(v, str) and v.strip() for v in reviews.values())
        or not isinstance(e["rulesets"], dict)
    ):
        raise ValueError("Direct worker review")


def multipart(files):
    if set(files) != set(SOURCE) or any(digest(files[k]) != pin for k, pin in SOURCE.items()):
        raise ValueError("Unexpected quota worker source")
    boundary = "br-" + secrets.token_hex(24)
    if any(boundary.encode() in raw for raw in files.values()):
        raise ValueError("Multipart boundary collision")
    fields = json.dumps(
        {"entrypoint_path": "index.ts", "name": SLUG, "verify_jwt": True, "static_patterns": []}
    )
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="metadata"\r\n\r\n{fields}\r\n'.encode()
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


def deploy(project, files, token, previous, *, call, before_write, checkpoint=lambda _: None):
    if not re.fullmatch(r"[a-z0-9]{20}", project) or not token.strip():
        raise ValueError("Invalid Edge target")
    checkpoint("PREDECESSOR_EXPECTED_METADATA")
    prior = metadata(previous, 2)
    endpoint = API + project + "/functions/"
    checkpoint("PREDECESSOR_HTTP")
    try:
        status, actual = call(endpoint + SLUG, token=token)
    except HTTPError as error:
        code = error.code if type(error.code) is int and 100 <= error.code <= 599 else 0
        checkpoint(f"PREDECESSOR_HTTP_STATUS_{code}")
        raise
    checkpoint("PREDECESSOR_RESPONSE_METADATA")
    if status != 200 or not same_predecessor(actual, prior):
        raise ValueError("Predecessor drift")
    checkpoint("MULTIPART")
    data, content_type = multipart(files)
    checkpoint("REAUTHORIZE_AND_DB_GUARD")
    before_write()
    checkpoint("PREDECESSOR_RECHECK")
    status, actual = call(endpoint + SLUG, token=token)
    if status != 200 or not same_predecessor(actual, prior):
        raise ValueError("Predecessor changed before write")
    checkpoint("EDGE_WRITE")
    status, row = call(
        endpoint + "deploy?slug=" + SLUG,
        method="POST",
        token=token,
        data=data,
        content_type=content_type,
    )
    if status != 201:
        raise ValueError("Unexpected Edge deploy status")
    installed = metadata(row, 3)
    if (
        installed["id"] != prior["id"]
        or installed["ezbr_sha256"] == prior["ezbr_sha256"]
        or ("source_sha256" in prior and installed.get("source_sha256") == prior["source_sha256"])
    ):
        raise ValueError("Worker replacement not confirmed")
    checkpoint("EDGE_READBACK")
    status, actual = call(endpoint + SLUG, token=token)
    observed = metadata(actual, 3)
    if status != 200 or any(observed.get(k) != v for k, v in installed.items()):
        raise ValueError("Edge readback drift")
    if "source_sha256" in prior and observed.get("source_sha256") == prior["source_sha256"]:
        raise ValueError("Edge readback predecessor source retained")
    checkpoint("UNSIGNED_REJECTION")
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
    return observed
