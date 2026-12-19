"""Protected update of the existing inactive EODHD worker to direct receipt transport."""

import json
import re
import secrets
from datetime import datetime
from urllib.error import HTTPError

from scripts.eodhd_direct_sql_release import ACL, NEW_FINGERPRINT, baseline_guard
from scripts.eodhd_edge_release import API, SLUG
from scripts.eodhd_edge_release import SOURCE as OLD_SOURCE
from scripts.eodhd_runtime_bridge import IDLE, _block
from scripts.eodhd_runtime_bridge_release import canonical
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "EODHD_DIRECT_EDGE"
SCOPE = "EODHD_DISABLED_DIRECT_EDGE_PRODUCTION_RELEASE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
SOURCE = {
    "index.ts": "e4d8e8511b03b60e2bcc03c99490ae00bad0f9c6a9ed8268ddbdbc54d91f6dbf",
    "capture_response_v1.mjs": OLD_SOURCE["capture_response_v1.mjs"],
}
REVIEWS = {"exact_source", "hosted_inverse", "sql_installed", "inactive_only", "jwt"}


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid source commit")
    overlay = read(commit, "scripts/p01_direct_transport_candidate.mjs")
    note = read(commit, "architecture/P01-EODHD-DIRECT-TRANSPORT-QUALIFICATION.md")
    if any(v.encode() not in overlay for v in OLD_SOURCE.values()) or (
        SOURCE["index.ts"].encode() not in note
    ):
        raise ValueError("Direct worker source pins missing")
    return digest(
        canonical(
            {
                "commit": commit,
                "scope": SCOPE,
                "source": SOURCE,
                "predecessor": OLD_SOURCE,
                "overlay": digest(overlay),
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
    if any(
        not 0 < len(raw) <= 128 * 1024 or digest(raw) != SOURCE[k] for k, raw in result.items()
    ):
        raise ValueError("Direct worker source drift")
    return result


def metadata(row, version):
    if (
        row.get("slug") != SLUG
        or row.get("status") != "ACTIVE"
        or row.get("verify_jwt") is not True
        or type(row.get("version")) is not int
        or row["version"] != version
        or not re.fullmatch(r"[a-f0-9-]{36}", row.get("id", ""))
        or not HEX.fullmatch(row.get("ezbr_sha256", ""))
        or (version == 1 and not HEX.fullmatch(row.get("source_sha256", "")))
        or ("source_sha256" in row and not HEX.fullmatch(row["source_sha256"]))
    ):
        raise ValueError("Unexpected Edge metadata")
    value = {k: row[k] for k in ("id", "version", "ezbr_sha256")}
    if "source_sha256" in row:
        value["source_sha256"] = row["source_sha256"]
    return value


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
        or not HEX.fullmatch(e["baseline_sha256"])
        or not HEX.fullmatch(e["sql_receipt_sha256"])
    ):
        raise ValueError("Direct worker evidence identity")
    old = e["previous_metadata"]
    metadata(old, 1)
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


def baseline(evidence):
    receipt = evidence["sql_receipt_sha256"]
    if not HEX.fullmatch(receipt):
        raise ValueError("Invalid SQL installed receipt")
    return (
        "BEGIN READ ONLY;\n"
        + baseline_guard(evidence["baseline_sha256"])
        + _block(
            IDLE
            + ACL
            + f"IF ({NEW_FINGERPRINT}) IS DISTINCT FROM '{receipt}' "
            "THEN RAISE EXCEPTION 'P01_DIRECT_SQL_DRIFT'; END IF;"
        )
        + "SELECT true; ROLLBACK;\n"
    )


def multipart(files):
    if set(files) != set(SOURCE) or any(digest(files[k]) != pin for k, pin in SOURCE.items()):
        raise ValueError("Unexpected direct worker source")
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


def deploy(project, files, token, previous, *, call, before_write):
    if not re.fullmatch(r"[a-z0-9]{20}", project) or not token.strip():
        raise ValueError("Invalid Edge target")
    prior = metadata(previous, 1)
    endpoint = API + project + "/functions/"
    status, actual = call(endpoint + SLUG, token=token)
    if status != 200 or metadata(actual, 1) != prior:
        raise ValueError("Predecessor drift")
    data, content_type = multipart(files)
    before_write()
    status, actual = call(endpoint + SLUG, token=token)
    if status != 200 or metadata(actual, 1) != prior:
        raise ValueError("Predecessor changed before write")
    status, row = call(
        endpoint + "deploy?slug=" + SLUG,
        method="POST",
        token=token,
        data=data,
        content_type=content_type,
    )
    if status != 201:
        raise ValueError("Unexpected Edge deploy status")
    installed = metadata(row, 2)
    if (
        installed["id"] != prior["id"]
        or installed["ezbr_sha256"] == prior["ezbr_sha256"]
        or installed.get("source_sha256") == prior["source_sha256"]
    ):
        raise ValueError("Worker replacement not confirmed")
    status, actual = call(endpoint + SLUG, token=token)
    observed = metadata(actual, 2)
    if status != 200 or any(observed.get(k) != v for k, v in installed.items()):
        raise ValueError("Edge readback drift")
    if observed.get("source_sha256") == prior["source_sha256"]:
        raise ValueError("Edge readback predecessor source retained")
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
