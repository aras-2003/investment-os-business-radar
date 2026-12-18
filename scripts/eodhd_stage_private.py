"""Rebuild P01's exact private data-only input from qualified evidence."""

import base64
import json

from scripts.deploy_bls_cutover import private_api
from scripts.eodhd_stage_candidate import HEX
from scripts.eodhd_stage_executor import SCOPE, prepare_plan
from scripts.eodhd_stage_release import SHA, digest, read_commit_file

PATH = "releases/packages/eodhd-stage/qualification-v2/"
FILES = (
    "evidence.json",
    "target-dependency-components.sql",
    "target-dependency-fingerprints.sql",
    "target-scope-rehearsal.sql",
)
MAX_BYTES = 512 * 1024


def read_qualification(private, name, fetch=private_api):
    if not SHA.fullmatch(private) or name not in (*FILES, "manifest.json"):
        raise ValueError("Invalid qualification identity")
    path = PATH + name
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
        raise ValueError("Invalid private qualification file")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("Private qualification size mismatch")
    return raw


def _validated_evidence(files):
    m = json.loads(files["manifest.json"])
    if (
        set(files) != {*FILES, "manifest.json"}
        or type(m.get("schema_version")) is not int
        or m["schema_version"] != 1
        or m.get("package") != "EODHD_STAGE"
        or m.get("scope") != "TARGET_SCOPE_QUALIFICATION_ONLY"
        or set(m["files"]) != set(FILES)
        or any(digest(files[k]) != m["files"][k] for k in FILES)
    ):
        raise ValueError("Qualification manifest drift")
    e = json.loads(files["evidence.json"])
    scope = e["target_scope"]
    prod = e["target_catalog"]["production"]
    checks = (
        "temp_removed",
        "eodhd_denied_before_and_after",
        "sec_row_and_hash_preserved",
        "restored_original_hash",
    )
    if (
        type(e.get("schema_version")) is not int
        or e["schema_version"] != 1
        or e["package"] != "EODHD_STAGE"
        or e["status"] != "TARGET_SCOPE_QUALIFIED_NOT_DEPLOYABLE"
        or not SHA.fullmatch(e["public_main"])
        or e["main_ci"]["success"] is not True
        or e["main_ci"]["checks"] != 8
        or scope["marker"] != "P01_EXACT_TARGET_SCOPE_TEMP_ROUNDTRIP_PASS"
        or any(scope[k] is not True for k in checks)
        or scope["eodhd_allowed"] != 8
        or scope["invalid_denied"] != 11
        or prod["stage_functions_present"] != 0
        or prod["stage_result_present"] is not False
        or prod["stage_trigger_present"] is not False
        or e["writes"] != {"production": 0, "provider_calls": 0, "scheduler_changes": 0}
        or not e["limitations"]
    ):
        raise ValueError("Required target qualification evidence missing")
    return e


def build_inputs(commit, files):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid source identity")
    e = _validated_evidence(files)
    # This file is NEVER executed; extract the original catalog expression only.
    parts = files["target-scope-rehearsal.sql"].decode().split("$p01_prior$")
    if len(parts) != 3 or not HEX.fullmatch(e["target_scope"]["sha256"]):
        raise ValueError("Original scope evidence missing")
    prior = parts[1]
    if (
        digest(prior.encode()) != e["target_scope"]["sha256"]
        or "SEC_DAILY_INDEX_TEXT_V1" not in prior
        or "EODHD_CURRENT_EOD_V1" in prior
    ):
        raise ValueError("Original scope evidence drift")
    return (
        json.dumps(
            {
                "schema_version": 1,
                "scope": SCOPE,
                "public_source_commit": commit,
                "qualification_sha256": digest(files["manifest.json"]),
                "baseline_sha256": e["target_scope"]["sha256"],
                "prior_scope": prior,
                "dependencies": e["target_catalog"]["production_components"],
                "cron_sha256": e["target_catalog"]["production"]["scheduler_fingerprint"],
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def load_plan(commit, private, read=read_qualification, source=read_commit_file):
    files = {name: read(private, name) for name in (*FILES, "manifest.json")}
    raw = build_inputs(commit, files)
    return prepare_plan(commit, raw, digest(raw), source), digest(files["manifest.json"])
