"""Pinned ETFIQ activation and safe stop, using existing protected CD."""

import base64
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from scripts import etfiq_stage_release as stage
from scripts.deploy_bls_cutover import private_api
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

ACTIVATION = "ETFIQ_ACTIVATION"
STOP = "ETFIQ_STOP"
TRANSFER = "ETFIQ_TEST_TRANSFER"
RESTORE = "ETFIQ_TEST_RESTORE"
PACKAGES = {ACTIVATION, STOP, TRANSFER, RESTORE}
TRANSFER_DATE = "2026-12-15"
TRANSFER_TICK_SHA256 = "cde003e55f79d095cdec56f52426b7aaea790f968b875ed2c3b36e08840f2566"
CANDIDATE_SHA256 = "72c503358d528c2de26887a3cb2ed26a0ec619cf70cc461abf95ab8e040f199a"
PREFIX = "releases/packages/etfiq-activation/v1/"
FILES = (
    "forward-draft.sql",
    "stop.sql",
    "verification.sql",
    "stop-verification.sql",
    "qualification.json",
    "natural-cycle-readback.sql",
    "stop-evidence.json",
    "natural-consumer-readback-draft.sql",
    "transfer.sql",
    "restore.sql",
    "transfer-readback.sql",
    "transfer-verification.sql",
    "restore-verification.sql",
)
LIVE = "natural-test-evidence.json"
HEX = re.compile(r"[0-9a-f]{64}")


def candidate_digest(commit, read=read_commit_file):
    stage.candidate_digest(commit, read)
    return CANDIDATE_SHA256


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def read_file(private, name, fetch=private_api):
    if not SHA.fullmatch(private) or name not in (*FILES, "manifest.json", LIVE):
        raise ValueError("Invalid ETFIQ activation artifact identity")
    path = PREFIX + name
    row = fetch(f"contents/{path}?ref={private}")
    if (
        row.get("type") != "file"
        or row.get("path") != path
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= stage.MAX_BYTES
        or not isinstance(row.get("content"), str)
        or len(row["content"]) > 2 * stage.MAX_BYTES
    ):
        raise ValueError("Invalid ETFIQ activation artifact")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("ETFIQ activation artifact size mismatch")
    return raw


def validate_evidence(evidence, package, commit, candidate, now):
    if (
        package not in PACKAGES
        or evidence["scope"] != f"{package}_PRODUCTION_RELEASE_V1"
        or not SHA.fullmatch(commit)
        or evidence["commit"] != commit
        or candidate != CANDIDATE_SHA256
        or evidence["candidate_sha256"] != candidate
        or not SHA.fullmatch(evidence["private_commit"])
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["activation_allowed"] is not (package == ACTIVATION)
    ):
        raise ValueError("ETFIQ activation or stop release identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    reviews = evidence["reviews"]
    if (
        stamp.tzinfo is None
        or not 0 <= (now - stamp).total_seconds() <= 86400
        or not isinstance(reviews, dict)
        or set(reviews) != {"exact_source", "hosted_test", "corrective", "consumers"}
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("ETFIQ activation review missing or stale")
    if package == ACTIVATION and not HEX.fullmatch(evidence.get("natural_test_sha256", "")):
        raise ValueError("ETFIQ actual natural TEST evidence required")


def validate_live(raw, expected_sha):
    if digest(raw) != expected_sha:
        raise ValueError("ETFIQ natural TEST evidence digest mismatch")
    row = json.loads(raw)
    start = datetime.fromisoformat(row["dispatched_at"])
    finish = datetime.fromisoformat(row["receipt_finalized_at"])
    transfer_checked = datetime.fromisoformat(row["prod_transfer_verified_at"])
    count = row["receipts"]
    totals = [row[key] for key in ("saved", "no_new", "failed")]
    if (
        row["candidate_sha256"] != CANDIDATE_SHA256
        or row["environment"] != "TEST"
        or row["transport"] != "LIVE_HTTP"
        or row["timing_basis"] != "DATABASE_CLOCK"
        or row["calendar_basis"] != "NATURAL_SLOT"
        or row["prod_transfer_tick_sha256"] != TRANSFER_TICK_SHA256
        or row["prod_transfer_permitted"] is not True
        or type(row["prod_batch_count"]) is not int
        or row["prod_batch_count"] != 0
        or transfer_checked.tzinfo is None
        or transfer_checked > start
        or transfer_checked.astimezone(ZoneInfo("Europe/Warsaw")).date().isoformat()
        != TRANSFER_DATE
        or row["proof_status"] != "OBSERVED_INTERNAL_EVIDENCE"
        or not re.fullmatch(r"AUTO-ETFIQ-[0-9]{8}-[0-9]{4}", row["run_key"])
        or start.tzinfo is None
        or finish.tzinfo is None
        or start.astimezone(ZoneInfo("Europe/Warsaw")).date().isoformat() != TRANSFER_DATE
        or finish.astimezone(ZoneInfo("Europe/Warsaw")).date().isoformat() != TRANSFER_DATE
        or row["run_key"] not in {"AUTO-ETFIQ-20261215-0800", "AUTO-ETFIQ-20261215-2000"}
        or not 0 < (finish - start).total_seconds() <= 600
        or type(row["page_requests"]) is not int
        or not 1 <= row["page_requests"] <= 4
        or type(count) is not int
        or not 1 <= count <= 61
        or type(row["valid_bindings"]) is not int
        or row["valid_bindings"] != count
        or any(type(value) is not int or value < 0 for value in totals)
        or sum(totals) != count
        or sum(totals[:2]) == 0
        or row["dr04_parity"] is not True
        or row["dr05_parity"] is not True
        or row["consumer_parity"] is not True
        or not HEX.fullmatch(row["evidence_sha256"])
    ):
        raise ValueError("ETFIQ natural TEST gate not met")


def prepare(private, package, evidence, read=read_file):
    if package not in PACKAGES:
        raise ValueError("ETFIQ package not admitted")
    raw = read(private, "manifest.json")
    if digest(raw) != CANDIDATE_SHA256:
        raise ValueError("ETFIQ activation manifest identity drift")
    manifest = json.loads(raw)
    if (
        set(manifest) != {"schema_version", "scope", "files"}
        or type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
        or manifest["scope"] != "ETFIQ_ACTIVATION_AND_STOP_V1"
        or set(manifest["files"]) != set(FILES)
    ):
        raise ValueError("ETFIQ activation manifest invalid")
    files = {name: read(private, name) for name in FILES}
    if any(digest(raw) != manifest["files"][name] for name, raw in files.items()):
        raise ValueError("ETFIQ activation artifact digest mismatch")
    qualification = json.loads(files["qualification.json"])
    proof = qualification["prior_evidence"]
    if (
        qualification["scope"] != "ETFIQ_ACTIVATION_PRELIVE_TEST_ONLY"
        or proof["historical_silver_gold_12_of_12"] is not True
        or proof["actual_config_missing_response_61_of_61"] is not True
        or proof["safe_stop_drain_and_block"] is not True
        or proof["legacy_health_audit_equal_except_checked_at"] is not True
        or proof["health_sources"] != 9
        or proof["rollback_clean"] is not True
        or proof["mandatory_flow_consumer_18_of_18"] is not True
        or proof["exact_safe_tick_success_61_of_61"] is not True
        or proof["single_day_transfer_guard"] is not True
        or proof["test_disabled_route_installed"] is not True
        or qualification["transfer_warsaw_date"] != TRANSFER_DATE
        or qualification["transfer_tick_sha256"] != TRANSFER_TICK_SHA256
    ):
        raise ValueError("ETFIQ scoped rehearsal incomplete")
    if package == ACTIVATION:
        validate_live(read(private, LIVE), evidence["natural_test_sha256"])
        name, check = "forward-draft.sql", "verification.sql"
    elif package == STOP:
        name, check = "stop.sql", "stop-verification.sql"
    elif package == TRANSFER:
        name, check = "transfer.sql", "transfer-verification.sql"
    else:
        name, check = "restore.sql", "restore-verification.sql"
    body = "BEGIN;\n" + stage.CRON_PRE + files[name].decode() + "\n"
    body += files[check].decode() + "\n" + stage.CRON_POST
    readback = "BEGIN;\n" + stage.CRON_PRE + files[check].decode() + "\n"
    readback += stage.CRON_POST + "ROLLBACK;\n"
    return body, readback
