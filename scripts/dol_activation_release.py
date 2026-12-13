"""Immutable, qualified private SQL activation artifact for the existing DOL route."""

import base64
import json
import re
from datetime import datetime

from scripts.deploy_bls_cutover import private_api
from scripts.release_evidence import SHA, digest, verify_main

PACKAGE = "DOL"
SCOPE = "DOL_SQL_ACTIVATION_PRODUCTION_RELEASE_V1"
CANDIDATE_SHA256 = "aabc2efcdc6c96c34306575d6032b9c7345e82c2a4216a119a00c0602dd0c5f7"
FILES = (
    "forward.sql",
    "rollback.sql",
    "verification.sql",
    "activation_gate.sql",
    "baseline.json",
    "test-evidence.json",
    "prod-smoke-evidence.json",
)
REVIEWS = {
    "integrated_test",
    "rollback",
    "signed_prod_transport",
    "exact_artifact",
    "calendar_quarantine",
    "production_baseline",
    "existing_scheduler",
}
CRON_CATALOG = """SELECT encode(sha256(convert_to(
    coalesce(jsonb_agg(to_jsonb(j) ORDER BY jobid)::text,'[]'),'UTF8')),'hex')
    FROM cron.job j"""
CRON_PRE = f"""DO $cron_pre$
BEGIN
 IF current_user <> 'postgres' OR current_database() <> 'postgres'
 OR (SELECT count(*) FROM cron.job WHERE jobname='business-radar-macro-html-autonomous')<>1
 OR NOT EXISTS (
   SELECT 1 FROM cron.job WHERE jobname='business-radar-macro-html-autonomous'
   AND active AND schedule='*/5 * * * *' AND username='postgres' AND database='postgres'
   AND lower(btrim(command)) IN ('select radar_runtime.macro_html_tick_v1();',
                                 'select radar_runtime.macro_html_tick_v1()')
 ) THEN RAISE EXCEPTION 'DOL_EXISTING_CRON_MISMATCH'; END IF;
 PERFORM set_config('br.dol.cron_sha', ({CRON_CATALOG}), true);
END;
$cron_pre$;
"""
CRON_POST = f"""DO $cron_post$
BEGIN
 IF ({CRON_CATALOG}) IS DISTINCT FROM current_setting('br.dol.cron_sha',true)
 THEN RAISE EXCEPTION 'DOL_CRON_CHANGED'; END IF;
END;
$cron_post$;
"""


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return CANDIDATE_SHA256


def read_file(private, name, fetch=private_api):
    if not SHA.fullmatch(private) or name not in (*FILES, "manifest.json"):
        raise ValueError("Invalid DOL activation artifact identity")
    path = f"releases/packages/dol/log-constraint-repair-v1/{name}"
    row = fetch(f"contents/{path}?ref={private}")
    if (
        row.get("type") != "file"
        or row.get("path") != path
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= 128 * 1024
        or not isinstance(row.get("content"), str)
        or len(row["content"]) > 256 * 1024
    ):
        raise ValueError("Invalid DOL activation artifact")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("DOL activation artifact size mismatch")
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
        or evidence["signed_transport_status"] != "PASS"
        or evidence["activation_scope"] != "EXISTING_MACRO_CRON_ONLY"
    ):
        raise ValueError("DOL activation release identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("DOL activation review freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(v, str) and v.strip() for v in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("DOL activation review missing")


def prepare(private, project, read=read_file):
    if not SHA.fullmatch(private) or not re.fullmatch(r"[a-z0-9]{20}", project):
        raise ValueError("Invalid DOL activation target")
    raw = read(private, "manifest.json")
    if digest(raw) != CANDIDATE_SHA256:
        raise ValueError("DOL activation manifest not pinned")
    manifest = json.loads(raw)
    if (
        set(manifest) != {"schema_version", "package", "scope", "files"}
        or type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
        or manifest["package"] != PACKAGE
        or manifest["scope"] != "DOL_LOG_CONSTRAINT_REPAIR_QUALIFIED_V1"
        or not isinstance(manifest["files"], dict)
        or set(manifest["files"]) != set(FILES)
    ):
        raise ValueError("DOL activation manifest shape")
    files = {name: read(private, name) for name in FILES}
    if any(digest(raw) != manifest["files"][name] for name, raw in files.items()):
        raise ValueError("DOL activation artifact drift")
    test = json.loads(files["test-evidence.json"])["latest_integrated_rehearsal"]
    smoke = json.loads(files["prod-smoke-evidence.json"])
    if (
        test["actual_test"] != "PASS"
        or not test["positive_rollback"].startswith("PASS;")
        or not test["negative_rollback"].startswith("PASS;")
        or test["calendar_gate"] != "PASS positive and negative regression"
        or test.get("schema_clone_test")
        != "OLD_REJECTS_NEW_ACCEPTS_UNKNOWN_REJECTS_ROLLBACK_RESTORES"
        or smoke["scope"] != "DOL_PROD_SIGNED_TRANSPORT_SMOKE"
        or smoke["project_ref"] != project
        or smoke["status"] != "PASS"
        or smoke["http_status"] != 200
        or smoke["vault_count"] != 3
        or smoke["rows"] != 2
        or smoke["signing_key_alignment"] != "VERIFIED_BY_HMAC"
        or smoke["capture_status"] != "CAPTURED_NOT_INGESTED"
        or smoke["sql_activation"] is not False
    ):
        raise ValueError("DOL signed transport or regression not qualified")
    forward = files["forward.sql"].decode()
    verification = files["verification.sql"].decode()
    gate = files["activation_gate.sql"].decode()
    body = (
        "BEGIN;\n"
        + f"SET LOCAL br.dol.project_ref='{project}';\n"
        + CRON_PRE
        + forward
        + "\n"
        + verification
        + "\n"
        + gate
        + "\n"
        + CRON_POST
    )
    return body, "BEGIN READ ONLY;\n" + verification + "\nROLLBACK;\n"
