"""Bounded historical import from retained private data, never private executable SQL."""

import base64
import json
import re
from datetime import datetime

from scripts.nbp_archive_parity import YEARS, archive_url, reconcile
from scripts.nbp_history_candidate import request_plan
from scripts.release_evidence import SHA, digest, read_commit_file

ROOT = "captures/nbp/history-20261212/"
MANIFEST_SHA = "e3aedf75e14955dc6acac5507f7a60d2bcb09e78b67853249eb7d32746f43e84"
HEX = re.compile(r"[0-9a-f]{64}")
PATHS = (
    "scripts/templates/nbp_history_bronze.sql.in",
    "scripts/templates/nbp_history_silver.sql.in",
)
PROVIDER = "NBP official Table A API + annual CSV history"
REVIEWS = {
    "source_capture_and_parity",
    "test_rollback_and_replay",
    "production_schema_and_existing_usd",
    "historical_only_scope",
}
EXPECTED = {
    **{
        f"archive-{year}.base64": (archive_url(year), "NBP_FX_HISTORY_CSV_V1", "text/csv")
        for year in YEARS
    },
    **{
        f"api-{i:02}.base64": (url, "NBP_FX_HISTORY_API_V1", "application/json")
        for i, (_, _, url) in enumerate(request_plan(), 1)
    },
}


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid commit")
    files = {path: digest(read(commit, path)) for path in PATHS}
    return digest(
        json.dumps(
            {"commit": commit, "manifest_sha256": MANIFEST_SHA, "files": files},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    )


def verify(repo, commit, run_id):
    from scripts.release_evidence import verify_main

    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def private_read(revision, name, fetch):
    if not SHA.fullmatch(revision) or name not in {*EXPECTED, "manifest.json"}:
        raise ValueError("Invalid private capture identity")
    path = ROOT + name
    row = fetch(f"contents/{path}?ref={revision}")
    if (
        row.get("type") != "file"
        or row.get("path") != path
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= 700000
        or not isinstance(row.get("content"), str)
        or len(row["content"]) > 1000000
    ):
        raise ValueError("Invalid private capture file")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("Private capture size")
    return raw


def validate_manifest(raw):
    if digest(raw) != MANIFEST_SHA:
        raise ValueError("Historical manifest digest")
    manifest = json.loads(raw)
    if (
        manifest["scope"] != "NBP_HISTORY_PRIVATE_CAPTURE_NOT_CANONICAL"
        or manifest["archive_parity"] is not True
        or manifest["publication_count"] != 504
        or manifest["observation_count"] != 3024
        or len(manifest["captures"]) != 11
        or {x["path"] for x in manifest["captures"]} != set(EXPECTED)
    ):
        raise ValueError("Historical manifest identity")
    for row in manifest["captures"]:
        expected = EXPECTED[row["path"]]
        actual = (row["source_url"], row["source_profile"], row["media_type"])
        stamp = datetime.fromisoformat(row["retrieved_at"])
        if (
            actual != expected
            or row["parser_version"] != "1.0.0"
            or type(row["bytes"]) is not int
            or not 0 < row["bytes"] <= 524288
            or not HEX.fullmatch(row["body_sha256"])
            or stamp.tzinfo is None
            or stamp.utcoffset() is None
        ):
            raise ValueError("Historical capture metadata")
    return manifest


def load_captures(revision, fetch):
    from scripts.deploy_bls_cutover import PRIVATE

    info = fetch("")
    if info.get("full_name") != PRIVATE or info.get("private") is not True:
        raise ValueError("Invalid private repository")
    manifest = validate_manifest(private_read(revision, "manifest.json", fetch))
    payload, captures, archives = [], {}, {}
    for row in manifest["captures"]:
        raw = base64.b64decode(private_read(revision, row["path"], fetch).strip(), validate=True)
        if len(raw) != row["bytes"] or digest(raw) != row["body_sha256"]:
            raise ValueError("Historical body digest")
        payload.append(dict(row, body_b64=base64.b64encode(raw).decode("ascii")))
        if row["path"].startswith("archive-"):
            archives[int(row["path"][8:12])] = raw
        else:
            captures[row["path"]] = (raw, row["retrieved_at"])
    result = reconcile([captures[key] for key in sorted(captures)], archives)
    if result["publication_count"] != 504 or len(result["observations"]) != 3024:
        raise ValueError("Historical reconciliation")
    return manifest["captures"], payload


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != "NBP_HISTORY_PRODUCTION_RELEASE_V1"
        or evidence["commit"] != commit
        or evidence["candidate_sha256"] != candidate
        or not SHA.fullmatch(evidence["capture_commit"])
        or evidence["manifest_sha256"] != MANIFEST_SHA
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or not HEX.fullmatch(evidence["bronze_catalog_sha256"])
        or set(evidence["reviews"]) != REVIEWS
        or not all(isinstance(v, str) and v.strip() for v in evidence["reviews"].values())
    ):
        raise ValueError("Historical release evidence")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Historical release evidence age")


def render(commit, records, payload, read=read_commit_file):
    bronze, silver = (read(commit, path).decode("utf-8") for path in PATHS)
    if bronze.count("__PAYLOAD_HEX__") != 1 or silver.count("__MANIFEST_HEX__") != 1:
        raise ValueError("Historical SQL template identity")

    def encode(value):
        return json.dumps(value, separators=(",", ":")).encode().hex()

    return (
        bronze.replace("__PAYLOAD_HEX__", encode(payload))
        + "\n"
        + silver.replace("__MANIFEST_HEX__", encode(records))
    )
