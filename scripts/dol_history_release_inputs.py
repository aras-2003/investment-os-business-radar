"""Fixed DOL history release inputs and evidence validation; private bytes are data."""

import base64
import json
import re
from datetime import datetime

from scripts.dol_history_release import (
    ARCHIVE_COMMIT,
    MANIFEST_COMMIT,
    SCOPE,
    validate_manifest,
)
from scripts.dol_history_replay import CAPTURES, decode_original
from scripts.dol_history_variant import VARIANT, validate_variant
from scripts.release_evidence import SHA, digest, read_commit_file

PREFIX = "releases/evidence/dol/history/"
BASE = "business-radar/bronze/shared/capture_schema_v5.sql"
SILVER = "business-radar/silver/dol/history_schema_v1.sql"
MANIFEST = PREFIX + "replay-input-manifest-v1.json"
SOURCES = (
    VARIANT,
    "scripts/dol_history_variant.py",
    BASE,
    SILVER,
    "scripts/dol_history_candidate.py",
    "scripts/dol_release_capture.py",
    "scripts/dol_history_replay.py",
    "scripts/dol_history_package.py",
    "scripts/dol_history_release.py",
    "scripts/dol_history_release_inputs.py",
    "scripts/deploy_dol_history.py",
    "scripts/shared_bronze_release.py",
    "scripts/deploy_bls_cutover.py",
    "scripts/deploy_nbp_cutover.py",
)
REVIEWS = {
    "immutable_originals",
    "exact_target_scope_and_ledger",
    "hosted_test_rollback_and_readback",
    "capacity_and_live_preservation",
    "protected_release_admission",
}
DIGESTS = (
    "prod_baseline_catalog_sha256",
    "hosted_test_normalized_catalog_sha256",
    "hosted_test_fixture_sql_sha256",
    "hosted_test_evidence_sha256",
    "target_catalog_sha256",
    "live_tick_sha256",
    "rollback_sql_sha256",
    "forward_sql_sha256",
)


def candidate_digest(commit, read_file=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("DOL_HISTORY_COMMIT")
    hashes = {path: digest(read_file(commit, path)) for path in SOURCES}
    return digest(json.dumps(hashes, sort_keys=True).encode())


def verify(repo, commit, run_id):
    from scripts.release_evidence import verify_main

    verify_main(repo, commit, run_id)
    validate_variant(commit)
    return candidate_digest(commit)


def read_private(commit, path, fetch):
    allowed = {
        (MANIFEST_COMMIT, MANIFEST),
        *(
            (ARCHIVE_COMMIT, PREFIX + f"captures/{item[0][0].isoformat()}.pdf.b64")
            for item in CAPTURES
        ),
    }
    if (commit, path) not in allowed:
        raise ValueError("DOL_HISTORY_PRIVATE_PATH")
    row = fetch(f"contents/{path}?ref={commit}")
    if (
        row.get("type") != "file"
        or row.get("path") != path
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= 1048576
        or not isinstance(row.get("content"), str)
        or len(row["content"]) > 2 * 1048576
    ):
        raise ValueError("DOL_HISTORY_PRIVATE_METADATA")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("DOL_HISTORY_PRIVATE_LENGTH")
    return raw


def load_private(fetch):
    from scripts.deploy_bls_cutover import PRIVATE

    info = fetch("")
    if info.get("full_name") != PRIVATE or info.get("private") is not True:
        raise ValueError("DOL_HISTORY_PRIVATE_REPOSITORY")
    manifest = json.loads(read_private(MANIFEST_COMMIT, MANIFEST, fetch))
    validate_manifest(manifest)
    captures = [
        decode_original(read_private(ARCHIVE_COMMIT, row["path"], fetch), expected)
        for row, expected in zip(manifest["captures"], CAPTURES, strict=True)
    ]
    return captures, manifest


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or evidence["commit"] != commit
        or evidence["candidate_sha256"] != candidate
        or evidence["capture_commit"] != ARCHIVE_COMMIT
        or evidence["manifest_commit"] != MANIFEST_COMMIT
        or "test_catalog_sha256" in evidence
        or evidence["hosted_test_scope"] != "ISOLATED_NAMESPACE_ROLLBACK"
        or evidence["baseline_scope_version"] != 5
        or evidence["target_scope"] != "DOL_ONLY_V5_PLUS_HISTORY"
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or any(not re.fullmatch(r"[0-9a-f]{64}", evidence[key]) for key in DIGESTS)
        or evidence["hosted_test_normalized_catalog_sha256"] != evidence["target_catalog_sha256"]
    ):
        raise ValueError("DOL_HISTORY_RELEASE_IDENTITY")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("DOL_HISTORY_RELEASE_FRESHNESS")
    reviews = evidence["reviews"]
    if set(reviews) != REVIEWS or not all(
        isinstance(value, str) and value.strip() for value in reviews.values()
    ):
        raise ValueError("DOL_HISTORY_RELEASE_REVIEWS")
