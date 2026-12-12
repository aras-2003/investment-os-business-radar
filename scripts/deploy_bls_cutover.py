"""Protected BLS cutover; private Git is data, never an executable checkout."""

import base64
import io
import json
import os
import re
import subprocess
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from scripts.build_bls_cutover import ATOM, make_candidate
from scripts.check_managed_egress_scope import assess_scope
from scripts.check_nbp_cd_protection import exact_main, verify_protection
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.release_evidence import SHA, api, digest, read_commit_file, verify_main

PUBLIC = "aras-2003/investment-os-business-radar"
PRIVATE = PUBLIC + "-private"
WORKER = "radar_runtime.macro_html_tick_v1()"
BASELINE = "business-radar/bronze/shared/macro_html_tick_v1.sql"
INVENTORY = "database/manifests/bls-shared-baseline-v1.json"
GOLD = "database/manifests/gold-archive-closure-v1.json"
PACKAGE = "releases/packages/bls/2026-12-12-v1/"
HEX = re.compile(r"[0-9a-f]{64}")
REVIEWS = {
    "source_inventory",
    "dependency_and_schema_parity",
    "isolated_test_and_idempotency",
    "business_regression_and_lineage",
    "archive_regression",
    "performance_and_storage",
    "rollback_and_runtime_verification",
    "application_release_admission",
}


def check_origin():
    commit = os.environ["GITHUB_SHA"]
    private = os.environ["PRIVATE_SHA"]
    candidate = os.environ["CANDIDATE_SHA256"]
    if (
        os.environ["GITHUB_REPOSITORY"] != PUBLIC
        or os.environ["GITHUB_REF"] != "refs/heads/main"
        or os.environ["GITHUB_EVENT_NAME"] != "workflow_dispatch"
        or os.environ["GITHUB_ACTOR"] != PUBLIC.split("/")[0]
        or os.environ["GITHUB_RUN_ATTEMPT"] != "1"
        or not SHA.fullmatch(commit)
        or not SHA.fullmatch(private)
        or not HEX.fullmatch(candidate)
    ):
        raise ValueError("invalid run origin")
    return commit, private, candidate


def private_api(suffix):
    token = os.environ["BR_PRIVATE_READ_TOKEN"]
    if not token:
        raise ValueError("missing private read credential")
    endpoint = f"repos/{PRIVATE}" + (f"/{suffix}" if suffix else "")
    raw = subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", endpoint],
        env={"PATH": os.environ["PATH"], "GH_TOKEN": token},
        timeout=30,
        stderr=subprocess.DEVNULL,
    )
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("private response too large")
    return json.loads(raw)


def exact_private_main(commit, fetch=private_api):
    info = fetch("")
    branch = fetch("branches/main")
    if (
        not SHA.fullmatch(commit)
        or info.get("full_name") != PRIVATE
        or info.get("private") is not True
        or branch.get("name") != "main"
        or branch.get("commit", {}).get("sha") != commit
    ):
        raise ValueError("private main drift or visibility")


def private_file(commit, path, fetch=private_api):
    if not SHA.fullmatch(commit) or path not in {
        BASELINE,
        INVENTORY,
        GOLD,
        PACKAGE + "manifest.json",
        PACKAGE + "forward.sql",
        PACKAGE + "rollback.sql",
    }:
        raise ValueError("invalid private source path")
    row = fetch(f"contents/{path}?ref={commit}")
    if (
        row.get("type") != "file"
        or row.get("path") != path
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= 1024 * 1024
    ):
        raise ValueError("unexpected private source")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("private size mismatch")
    return raw


def check_approval(reviews, commit, private, candidate):
    expected = f"BLS {commit} {private} {candidate}"
    matching = [
        row
        for row in reviews
        if row.get("state") == "approved"
        and row.get("user", {}).get("login") == PUBLIC.split("/")[0]
        and any(env.get("name") == "production" for env in row.get("environments", []))
        and row.get("comment", "").strip() == expected
    ]
    if len(matching) != 1 or any(
        row.get("state") == "rejected"
        and any(env.get("name") == "production" for env in row.get("environments", []))
        for row in reviews
    ):
        raise ValueError("missing exact owner approval")


def validate_evidence(evidence, commit, private, candidate, now):
    if (
        evidence["scope"] != "BLS_PRODUCTION_RELEASE_V1"
        or evidence["commit"] != commit
        or evidence["private_commit"] != private
        or evidence["candidate_sha256"] != candidate
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or not HEX.fullmatch(evidence["inventory_sha256"])
        or not HEX.fullmatch(evidence["gold_inventory_sha256"])
        or not HEX.fullmatch(evidence["rehearsal_manifest_sha256"])
    ):
        raise ValueError("private release identity")
    timestamp = datetime.fromisoformat(evidence["reviewed_at"])
    if not timestamp.tzinfo or not 0 <= (now - timestamp).total_seconds() <= 86400:
        raise ValueError("private evidence freshness")
    if set(evidence["reviews"]) != REVIEWS or not all(
        isinstance(value, str) and value.strip() for value in evidence["reviews"].values()
    ):
        raise ValueError("private review references")
    if not isinstance(evidence["rulesets"], dict):
        raise ValueError("missing private ruleset review")


def prepare(commit, private, evidence, read=private_file):
    baseline = read(private, BASELINE)
    inventory = read(private, INVENTORY)
    gold = read(private, GOLD)
    rehearsal = read(private, PACKAGE + "manifest.json")
    if (
        digest(inventory) != evidence["inventory_sha256"]
        or digest(gold) != evidence["gold_inventory_sha256"]
        or digest(rehearsal) != evidence["rehearsal_manifest_sha256"]
    ):
        raise ValueError("private inventory drift")
    rows = json.loads(inventory)["objects"]
    workers = [row for row in rows if row["identity"] == WORKER and row["path"] == BASELINE]
    if len(rows) != 19 or len(workers) != 1 or workers[0]["sha256"] != digest(baseline):
        raise ValueError("worker inventory mismatch")
    expected = {}
    closure = json.loads(gold)["functions"]
    if len(closure) != 155:
        raise ValueError("unexpected Gold inventory")
    for row in rows:
        expected[row["identity"]] = row["sha256"]
    for row in closure:
        name = f"{row['schema']}.{row['proname']}({row['args']})"
        if name in expected and expected[name] != row["sha256"]:
            raise ValueError("dependency inventory conflict")
        expected[name] = row["sha256"]
    expected.pop(WORKER)
    if not expected or any(
        not re.fullmatch(r"(public|radar_runtime|investment_os_internal)\.[a-z_0-9]+\([^;]*\)", key)
        or not HEX.fullmatch(value)
        for key, value in expected.items()
    ):
        raise ValueError("dependency inventory invalid")
    raw = make_candidate(commit, baseline, workers[0]["sha256"])
    if digest(raw) != evidence["candidate_sha256"]:
        raise ValueError("candidate digest mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        for name in ("forward.sql", "rollback.sql"):
            actual = archive.read(name)
            if actual != read(private, PACKAGE + name):
                raise ValueError("rehearsed SQL drift")
            if digest(actual) != json.loads(rehearsal)["files"][name]:
                raise ValueError("rehearsal digest mismatch")
        return archive.read("forward.sql").decode(), manifest["candidate_sha256"], expected


def dependency_guard(expected):
    # Encode private metadata as hex; no private text enters the SQL syntax.
    payload = json.dumps(expected, sort_keys=True).encode().hex()
    return (
        "DO $deps$ BEGIN IF EXISTS (SELECT 1 FROM jsonb_each_text("
        "convert_from(decode('"
        + payload
        + "','hex'),'UTF8')::jsonb) e WHERE NOT EXISTS (SELECT 1 FROM pg_proc p "
        "JOIN pg_namespace n ON n.oid=p.pronamespace WHERE "
        "n.nspname||'.'||p.proname||'('||pg_get_function_identity_arguments(p.oid)||')'=e.key "
        "AND CASE WHEN p.prokind='f' THEN "
        "encode(sha256(convert_to(pg_get_functiondef(p.oid),'UTF8')),'hex')=e.value "
        "ELSE false END)) "
        "THEN RAISE EXCEPTION 'BLS_DEPENDENCY_DRIFT'; END IF; END $deps$;\n"
    )


def verify_database(env, evidence, commit, expected):
    catalog_sql = read_commit_file(commit, "tests/fixtures/managed_egress_catalog.sql").decode()
    catalog = json.loads(psql(env, "BEGIN READ ONLY;\n" + catalog_sql + "\nROLLBACK;"))
    status, _ = assess_scope(
        catalog,
        evidence["managed_egress"],
        family="BLS_EMP",
        target_ref=evidence["project_ref"],
        commit=commit,
        now=datetime.now(timezone.utc),
    )
    if status != "READY_FOR_SCOPED_REVIEW":
        raise ValueError("managed egress not qualified")
    psql(env, "BEGIN READ ONLY;\n" + dependency_guard(expected) + "ROLLBACK;")
    if psql(env, "SELECT current_user='postgres' AND current_database()='postgres';") != "t":
        raise ValueError("unexpected database role")


def verify_installed(env, commit, worker_sha):
    atom = read_commit_file(commit, ATOM).decode().split("$$")[1]
    result = psql(
        env,
        """
SELECT encode(sha256(convert_to(pg_get_functiondef(
    'radar_runtime.macro_html_tick_v1()'::regprocedure),'UTF8')),'hex')=:'worker_sha'
AND (SELECT prosrc FROM pg_proc
    WHERE oid='investment_os_internal.br_bronze_bls_request_body_v1(date)'::regprocedure)=:'atom'
AND (SELECT count(*) FROM cron.job WHERE active
    AND command='select radar_runtime.macro_html_tick_v1();')=1;
""",
        "-v",
        f"worker_sha={worker_sha}",
        "-v",
        f"atom={atom}",
    )
    if result != "t":
        raise ValueError("deployed definition or scheduler drift")


def main():
    write_started = False
    try:
        commit, private, candidate = check_origin()
        exact_main(commit)
        verify_main(PUBLIC, commit, os.environ["CI_RUN_ID"])
        if os.environ.get("BLS_MODE") == "verify":
            verify_protection(PUBLIC)
            print("PASS: public CI and visible protection; private candidate NOT verified")
            return 0
        if os.environ.get("BLS_MODE") != "deploy":
            raise ValueError("invalid release mode")
        evidence = json.loads(os.environ["BR_BLS_RELEASE_EVIDENCE"])
        validate_evidence(evidence, commit, private, candidate, datetime.now(timezone.utc))
        verify_protection(PUBLIC, evidence["rulesets"])
        reviews = json.loads(api(PUBLIC, f"actions/runs/{os.environ['GITHUB_RUN_ID']}/approvals"))
        check_approval(reviews, commit, private, candidate)
        exact_private_main(private)
        forward, worker_sha, expected = prepare(commit, private, evidence)
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            verify_database(env, evidence, commit, expected)
            exact_main(commit)
            exact_private_main(private)
            if not forward.startswith("BEGIN;\n") or not forward.endswith("COMMIT;\n"):
                raise ValueError("unexpected transaction boundary")
            sql = "BEGIN;\nSET LOCAL search_path=pg_catalog;\n" + dependency_guard(expected)
            write_started = True
            psql(env, sql + forward.removeprefix("BEGIN;\n"))
            verify_installed(env, commit, worker_sha)
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
        zipfile.BadZipFile,
    ):
        if write_started:
            print("BLOCKED: production outcome must be reconciled; do not retry automatically")
        else:
            print("BLOCKED: BLS protected release preflight failed (details redacted)")
        return 1
    print(f"DDL VERIFIED: BLS public {commit}, private {private}, candidate {candidate}")
    print("RUNTIME VERIFICATION PENDING: observe existing scheduler's next natural cycle")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
