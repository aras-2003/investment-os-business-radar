"""SEC_STAGE transaction planner; no production dispatch or credentials in this module."""

import json
import re
from dataclasses import dataclass

from scripts.candidate_private_preflight import FILES, read_file, verify_candidate
from scripts.release_evidence import SHA, digest

PACKAGE = "SEC_STAGE"
CANDIDATE_SHA256 = "253225e44af70461ac3f853680c874ab2599009140e74ebcd2d04257d21b313c"
REQUIRED_RESULTS = {
    "P03_STAGE_PINNED_INVERSE_PASS",
    "P03_PROD_READ_ONLY_PREFLIGHT_PASS",
    "P03_STAGE_VERIFY_INVERSE_GUARD_PASS",
    "P03_FIVE_RELATION_FINGERPRINTS_PASS",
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
