"""Exact SEC_STAGE artifact and transaction planner; never activate the source."""

import json
import re
from dataclasses import dataclass
from datetime import datetime

from scripts.candidate_private_preflight import FILES, read_file, verify_candidate
from scripts.release_evidence import SHA, digest, verify_main

PACKAGE = "SEC_STAGE"
SCOPE = "SEC_DISABLED_SCHEMA_STAGE_PRODUCTION_RELEASE_V1"
CANDIDATE_SHA256 = "973da64297911e8fa4468c7d692a22810207e71a31c98989a607d99fd263034b"
REVIEWS = {
    "exact_source",
    "hosted_test",
    "corrective",
    "production_baseline",
    "disabled_route",
    "full_relation_parity",
    "protected_preflight",
}
REQUIRED_RESULTS = {
    "P03_STAGE_PINNED_INVERSE_PASS",
    "P03_PROD_READ_ONLY_PREFLIGHT_PASS",
    "P03_STAGE_VERIFY_INVERSE_GUARD_PASS",
    "P03_FIVE_RELATION_FINGERPRINTS_PASS",
    "P03_FULL_RELATION_PARITY_PASS",
    "P03_FULL_RELATION_ROUNDTRIP_PASS",
    "P03_PINNED_FULL_PARITY_ROUNDTRIP_PASS",
}
BOUNDARY = re.compile(r"(?im)^\s*(?:BEGIN\s*;|COMMIT\s*;|ROLLBACK\s*;|END\s+TRANSACTION\s*;)")
CRON_CATALOG = """SELECT encode(sha256(convert_to(
    coalesce(jsonb_agg(to_jsonb(j) ORDER BY jobid)::text,'[]'),'UTF8')),'hex')
    FROM cron.job j"""
CRON_GUARD = """(SELECT count(*) FROM cron.job
    WHERE jobname='business-radar-sec-index-autonomous')<>1
 OR NOT EXISTS (SELECT 1 FROM cron.job
    WHERE jobname='business-radar-sec-index-autonomous' AND active
    AND schedule='4-59/5 * * * *' AND username='postgres' AND database='postgres'
    AND lower(btrim(command)) IN ('select radar_runtime.sec_index_tick_v1();',
                                 'select radar_runtime.sec_index_tick_v1()'))"""
CRON_PRE = f"""DO $sec_cron_pre$
BEGIN
 IF {CRON_GUARD} THEN RAISE EXCEPTION 'P03_EXISTING_CRON_DRIFT'; END IF;
 PERFORM set_config('br.sec.cron_sha', ({CRON_CATALOG}), true);
END $sec_cron_pre$;
"""
CRON_POST = f"""DO $sec_cron_post$
BEGIN
 IF {CRON_GUARD}
 OR ({CRON_CATALOG}) IS DISTINCT FROM current_setting('br.sec.cron_sha',true)
 THEN RAISE EXCEPTION 'P03_CRON_DRIFT'; END IF;
END $sec_cron_post$;
"""


@dataclass(frozen=True)
class RehearsalPlan:
    private_commit: str
    manifest_sha256: str
    body: str
    readback: str

    def rehearsal(self):
        return self.body + "ROLLBACK;\n"


def candidate_digest(commit):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid SEC public commit")
    return CANDIDATE_SHA256


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or not SHA.fullmatch(commit)
        or evidence["commit"] != commit
        or candidate != candidate_digest(commit)
        or evidence["candidate_sha256"] != candidate
        or not SHA.fullmatch(evidence["private_commit"])
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["activation_allowed"] is not False
        or evidence["stage_scope"] != "SCHEMA_ONLY"
        or evidence["transport_hold"] is not True
    ):
        raise ValueError("SEC staging release identity")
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
        raise ValueError("SEC staging review missing or stale")


def _forward_body(raw):
    text = raw.decode("utf-8")
    # Strip exactly the reviewed outer transaction; never allow a nested commit.
    lines = text.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if line == "BEGIN;\n"]
    if (
        len(starts) != 1
        or lines[-1:] != ["COMMIT;\n"]
        or any(not line.startswith("--") for line in lines[: starts[0]])
    ):
        raise ValueError("Invalid SEC forward transaction boundary")
    body = "".join(lines[starts[0] + 1 : -1])
    if not body.strip() or BOUNDARY.search(body) or re.search(r"(?m)^\s*\\", body):
        raise ValueError("Unexpected SEC forward transaction or psql command")
    return body


def _readback(raw):
    text = raw.decode("utf-8")
    if not text.strip() or BOUNDARY.search(text) or re.search(r"(?m)^\s*\\", text):
        raise ValueError("Unexpected SEC verification transaction or psql command")
    return text


def prepare_rehearsal(private, read=read_file):
    """Build a rollback-only plan from the exact candidate accepted by protected preflight."""
    if not SHA.fullmatch(private):
        raise ValueError("Invalid SEC private commit")
    # Read each file once; verify exactly the bytes subsequently composed.
    files = {name: read(PACKAGE, private, name) for name in (*FILES, "manifest.json")}

    def pinned_read(_package, _private, name):
        return files[name]

    if (
        digest(files["manifest.json"]) != CANDIDATE_SHA256
        or verify_candidate(PACKAGE, private, pinned_read) != CANDIDATE_SHA256
    ):
        raise ValueError("SEC candidate identity drift")
    evidence = json.loads(files["test-evidence.json"])
    if (
        evidence.get("status") != "CANDIDATE_NOT_DEPLOYABLE"
        or not REQUIRED_RESULTS <= set(evidence.get("results", []))
        or not evidence.get("limitations")
    ):
        raise ValueError("SEC candidate rehearsal evidence mismatch")
    forward = _forward_body(files["forward.sql"])
    verification = _readback(files["verification.sql"])
    # Corrective SQL is digest-checked but never composed into an execution.
    body = "BEGIN;\n" + CRON_PRE + forward + "\n" + verification + "\n" + CRON_POST
    readback = "BEGIN;\n" + CRON_PRE + verification + "\n" + CRON_POST + "ROLLBACK;\n"
    return RehearsalPlan(private, CANDIDATE_SHA256, body, readback)


def run_rehearsal(plan, commit, *, run, exact_main, exact_private_main):
    """Only rollback; check both identities before and after the caller's TEST runner."""
    exact_main(commit)
    exact_private_main(plan.private_commit)
    run(plan.rehearsal())
    exact_main(commit)
    exact_private_main(plan.private_commit)
