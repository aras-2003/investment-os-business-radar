"""Exact-source verifier for disabled ETFIQ staging, never for activation."""

import base64
import json
import re
from datetime import datetime

from scripts.deploy_bls_cutover import private_api
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "ETFIQ_STAGE"
SCOPE = "ETFIQ_DISABLED_STAGE_PRODUCTION_RELEASE_V1"
CANDIDATE_SHA256 = "0ea1574de26c1f59b84cf5c56f1d4f16995bac4922911f076ce2f4c695b4f0a4"
SOURCE_PIN = "architecture/ETFIQ-STAGE-V1-SOURCES.json"
SOURCE_PIN_SHA256 = "0be1a4dd0bb4617f695b7690cd6f719756b62d25a9360ab431a094408552676e"
FILES = ("forward.sql", "rollback.sql", "verification.sql", "test-evidence.json")
REVIEWS = {"exact_source", "hosted_test", "corrective", "production_baseline", "disabled_route"}
MAX_BYTES = 512 * 1024
HEX = re.compile(r"[0-9a-f]{64}")
CRON_CATALOG = """SELECT encode(sha256(convert_to(
    coalesce(jsonb_agg(to_jsonb(j) ORDER BY jobid)::text,'[]'),'UTF8')),'hex')
    FROM cron.job j"""
CRON_GUARD = """(SELECT count(*) FROM cron.job
    WHERE jobname='business-radar-etfiq-price-autonomous')<>1
 OR NOT EXISTS (SELECT 1 FROM cron.job
    WHERE jobname='business-radar-etfiq-price-autonomous' AND active
    AND schedule='3-59/5 * * * *' AND username='postgres' AND database='postgres'
    AND lower(btrim(command)) IN ('select radar_runtime.price_sources_tick_v1();',
                                 'select radar_runtime.price_sources_tick_v1()'))
 OR encode(sha256(convert_to(pg_get_functiondef(
    to_regprocedure('radar_runtime.price_sources_tick_v1()')),'UTF8')),'hex')
    IS DISTINCT FROM 'fcde9565fdf3679759b944aae89f99915bdab895644b5866875d2a7dec0691d6'"""
CRON_PRE = f"""DO $cron_pre$
BEGIN
 IF {CRON_GUARD} THEN RAISE EXCEPTION 'ETFIQ_EXISTING_CRON_DRIFT'; END IF;
 PERFORM set_config('br.etfiq.cron_sha', ({CRON_CATALOG}), true);
END;
$cron_pre$;
"""
CRON_POST = f"""DO $cron_post$
BEGIN
 IF {CRON_GUARD}
 OR ({CRON_CATALOG}) IS DISTINCT FROM current_setting('br.etfiq.cron_sha',true)
 THEN RAISE EXCEPTION 'ETFIQ_CRON_DRIFT'; END IF;
END;
$cron_post$;
"""


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid ETFIQ commit")
    raw = read(commit, SOURCE_PIN)
    if digest(raw) != SOURCE_PIN_SHA256:
        raise ValueError("ETFIQ pinned source set drift")
    pin = json.loads(raw)
    ledger = json.loads(read(commit, "architecture/migrations.json"))
    entries = ledger["migrations"]
    sources = pin["sources"]
    if (
        set(pin) != {"schema_version", "package", "scope", "sources"}
        or type(pin["schema_version"]) is not int
        or pin["schema_version"] != 1
        or pin["package"] != PACKAGE
        or pin["scope"] != "STAGING_ONLY_NO_ACTIVATION"
        or ledger["scope"] != "PUBLIC_TEST_REHEARSAL_ONLY"
        or not isinstance(sources, list)
        or len(sources) != 31
        or len({x["id"] for x in sources}) != 31
    ):
        raise ValueError("Invalid ETFIQ source closure")
    by_id = {x["id"]: x for x in entries}
    for item in sources:
        entry = by_id[item["id"]]
        path = item["path"]
        if (
            set(item) != {"id", "path", "sha256"}
            or entry["status"] != "TEST_ONLY"
            or entry["path"] != path
            or entry["sha256"] != item["sha256"]
            or not HEX.fullmatch(item["sha256"])
            or not re.fullmatch(r"business-radar/[a-zA-Z0-9_./-]+[.]sql", path)
            or any(part in {"", ".", ".."} for part in path.split("/"))
            or digest(read(commit, path)) != item["sha256"]
        ):
            raise ValueError("ETFIQ source identity drift")
    return CANDIDATE_SHA256


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def read_file(private, name, fetch=private_api):
    if not SHA.fullmatch(private) or name not in (*FILES, "manifest.json"):
        raise ValueError("Invalid ETFIQ private artifact identity")
    path = f"releases/packages/etfiq-stage/staging-v1/{name}"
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
        raise ValueError("Invalid ETFIQ private artifact")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("ETFIQ private artifact size mismatch")
    return raw


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or not SHA.fullmatch(commit)
        or evidence["commit"] != commit
        or candidate != CANDIDATE_SHA256
        or evidence["candidate_sha256"] != candidate
        or not SHA.fullmatch(evidence["private_commit"])
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["activation_allowed"] is not False
        or evidence["stage_scope"] != "SCHEMA_RUNTIME_ONLY"
    ):
        raise ValueError("ETFIQ staging release identity")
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
        raise ValueError("ETFIQ staging review missing or stale")


def prepare(private, read=read_file):
    if not SHA.fullmatch(private):
        raise ValueError("Invalid ETFIQ private commit")
    raw = read(private, "manifest.json")
    if digest(raw) != CANDIDATE_SHA256:
        raise ValueError("ETFIQ manifest identity drift")
    manifest = json.loads(raw)
    if (
        set(manifest) != {"schema_version", "package", "scope", "files"}
        or type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
        or manifest["package"] != PACKAGE
        or manifest["scope"] != "ETFIQ_DISABLED_STAGE_TEST_REHEARSED_V1"
        or not isinstance(manifest["files"], dict)
        or set(manifest["files"]) != set(FILES)
    ):
        raise ValueError("Invalid ETFIQ manifest")
    files = {name: read(private, name) for name in FILES}
    if any(digest(raw) != manifest["files"][name] for name, raw in files.items()):
        raise ValueError("ETFIQ artifact digest mismatch")
    evidence = json.loads(files["test-evidence.json"])
    test = evidence["hosted_test"]
    if (
        evidence["scope"] != "STAGING_ONLY_NO_ACTIVATION"
        or test["result"] != "PASS_FORWARD_VERIFY_NEGATIVE_CORRECTIVE"
        or any(
            test[key] != "PASS"
            for key in (
                "forward",
                "independent_readback",
                "corrective",
                "reject_enabled_reservation",
                "reject_pending_dispatch",
                "predecessor_schema_fingerprints",
            )
        )
        or test["helper_absent_after_corrective"] is not True
        or test["etfiq_columns_after_corrective"] != 0
        or test["transaction_rollback_readback"]["runtime_match"] != 28
        or test["transaction_rollback_readback"]["reservation"] != "D"
    ):
        raise ValueError("ETFIQ staging rehearsal not qualified")
    forward = files["forward.sql"].decode()
    verification = files["verification.sql"].decode()
    # Readback uses a temporary catalog helper and removes it. No durable DDL.
    # The reviewed corrective artifact is checked but is never executed here.
    body = "BEGIN;\n" + CRON_PRE + forward + "\n" + verification + "\n" + CRON_POST
    readback = "BEGIN;\n" + CRON_PRE + verification + "\n" + CRON_POST + "ROLLBACK;\n"
    return body, readback
