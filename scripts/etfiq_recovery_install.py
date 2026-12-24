"""Install exactly the ETFIQ source that passed the protected real-job rehearsal."""

import base64
import json
import re
from datetime import datetime
from typing import NamedTuple

from scripts import etfiq_recovery_rehearsal as rehearsal
from scripts.deploy_bls_cutover import private_api
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "ETFIQ_RECOVERY_INSTALL"
SCOPE = "ETFIQ_RECOVERY_ATOMIC_INSTALL_V1"
CANDIDATE_SHA256 = "025e1642390ae8d74c9f9b24d1b2b20bcd74be3786e1b84d8c126a1a16e03c50"
FILES = {"postcommit.sql", "witness.json"}
REVIEWS = {"exact_source", "real_rehearsal", "source_profile_exception", "atomic_commit"}


class Prepared(NamedTuple):
    install: str
    postcommit: str
    baseline: str


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid public commit")
    raw = read(commit, "scripts/etfiq_recovery_install.py").decode()
    if f'CANDIDATE_SHA256 = "{CANDIDATE_SHA256}"' not in raw:
        raise ValueError("Install source pin drift")
    return CANDIDATE_SHA256


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def read_file(private, name, fetch=private_api):
    if not SHA.fullmatch(private) or name not in FILES | {"manifest.json"}:
        raise ValueError("Invalid install artifact identity")
    path = f"releases/packages/etfiq-recovery/installation-v1/{name}"
    row = fetch(f"contents/{path}?ref={private}")
    if (
        row.get("type") != "file"
        or row.get("path") != path
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= rehearsal.MAX_BYTES
        or not isinstance(row.get("content"), str)
        or len(row["content"]) > 2 * rehearsal.MAX_BYTES
    ):
        raise ValueError("Invalid install file")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("Install artifact size mismatch")
    return raw


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or evidence["commit"] != commit
        or candidate != CANDIDATE_SHA256
        or evidence["candidate_sha256"] != candidate
        or not SHA.fullmatch(evidence["private_commit"])
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["installation_allowed"] is not True
        or evidence["activation_allowed"] is not False
        or evidence["source_profile_exception"] != "OWNER_APPROVED_EXACT_WRITER_ONLY_2026-12-24"
        or evidence["rehearsal_manifest_sha256"] != rehearsal.CANDIDATE_SHA256
    ):
        raise ValueError("Install release identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    reviews = evidence["reviews"]
    if (
        stamp.tzinfo is None
        or not 0 <= (now - stamp).total_seconds() <= 86400
        or not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Install review missing or stale")


def validate_witness(raw):
    witness = json.loads(raw)
    if (
        witness["scope"] != SCOPE
        or witness["rehearsal"]
        != {
            "run_id": 51492157565,
            "job_id": 159130614144,
            "public_commit": "889958d0332ce3455218480beba2c35ab4a21c8f",
            "manifest_sha256": rehearsal.CANDIDATE_SHA256,
            "elapsed_ms": 68217.999,
            "metrics": 18,
            "models": 10,
            "attempts": 61,
            "http_pending": 0,
            "owner_approval": "PASS",
            "independent_rollback_readback": "PASS",
        }
        or witness["source_profile"]
        != {
            "helper_formatted_loc": 132,
            "writer_baseline_formatted_loc": 214,
            "writer_candidate_formatted_loc": 223,
            "limit": 200,
            "exception": "OWNER_APPROVED_EXACT_WRITER_ONLY_2026-12-24",
            "remediation": "SEPARATE_P02_FOLLOWUP",
        }
        or witness["post_rehearsal_readback"]
        != "PASS_ORIGINAL_CATALOG_61_FAILED_ZERO_ATTEMPTS_ZERO_ARCHIVES"
        or witness["commit_scope"] != "EXACT_TESTED_FORWARD_AND_REAL_JOB_ONLY"
        or witness["activation_allowed"] is not False
        or witness["scheduler_change_allowed"] is not False
    ):
        raise ValueError("Unqualified installation witness")


def prepare(private, read=read_file, read_rehearsal=rehearsal.read_file):
    raw = read(private, "manifest.json")
    if digest(raw) != CANDIDATE_SHA256:
        raise ValueError("Install manifest identity drift")
    manifest = json.loads(raw)
    if (
        set(manifest)
        != {"schema_version", "package", "scope", "rehearsal_manifest_sha256", "files"}
        or type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
        or manifest["package"] != PACKAGE
        or manifest["scope"] != SCOPE
        or manifest["rehearsal_manifest_sha256"] != rehearsal.CANDIDATE_SHA256
        or not isinstance(manifest["files"], dict)
        or set(manifest["files"]) != FILES
    ):
        raise ValueError("Install manifest contract")
    files = {name: read(private, name) for name in FILES}
    if any(digest(raw) != manifest["files"][name] for name, raw in files.items()):
        raise ValueError("Install file digest mismatch")
    validate_witness(files["witness.json"])
    # Cache and verify once; all bytes including the original rehearsal manifest are pinned.
    original = {name: read_rehearsal(private, name) for name in (*rehearsal.FILES, "manifest.json")}
    prepared = rehearsal.prepare(private, lambda _, name: original[name])
    if not prepared.real_job.endswith("ROLLBACK;\n"):
        raise ValueError("Unexpected rehearsal boundary")
    # The only change to the tested real-job transaction is its terminal boundary.
    install = prepared.real_job.removesuffix("ROLLBACK;\n") + "COMMIT;\n"
    postcommit = "\n".join(
        (
            "BEGIN READ ONLY;",
            rehearsal.fragment(original["verification.sql"]),
            rehearsal.fragment(original["protected-shared-postcondition.sql"]),
            rehearsal.fragment(files["postcommit.sql"]),
            "ROLLBACK;\n",
        )
    )
    return Prepared(install, postcommit, prepared.readback)
