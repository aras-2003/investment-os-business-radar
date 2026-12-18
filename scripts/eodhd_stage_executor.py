"""P01 disabled-stage execution core; not registered with protected CD.

The caller supplies a trusted protected authorization callback and DB runner.
No environment credentials, CLI, automatic retry or corrective commit.
"""

import json
from dataclasses import dataclass

from scripts.eodhd_stage_candidate import HEX
from scripts.eodhd_stage_corrective import STAGE_FINGERPRINT
from scripts.eodhd_stage_release import CRON, EXECUTION, TABLE, digest, read_commit_file
from scripts.eodhd_stage_scope import TABLE as BRONZE
from scripts.eodhd_stage_target import (
    PREFIX,
    _hash,
    inventory_sql,
    prepare_target_corrective,
    prepare_target_rehearsal,
    validate_inventory,
)

ROLLBACK = "ROLLBACK;\n"
INPUTS = {
    "schema_version",
    "scope",
    "public_source_commit",
    "qualification_sha256",
    "baseline_sha256",
    "prior_scope",
    "dependencies",
    "cron_sha256",
}
SCOPE = "EODHD_DISABLED_SCHEMA_STAGE_EXECUTION_CANDIDATE_V1"


@dataclass(frozen=True)
class Plan:
    commit: str
    candidate: str
    baseline: str
    prior: str
    rows: list
    cron: str
    forward: str


def prepare_plan(commit, raw, candidate, read=read_commit_file):
    """Regenerate SQL from immutable public source; private input is only data."""
    if not HEX.fullmatch(candidate) or digest(raw) != candidate or len(raw) > 512 * 1024:
        raise ValueError("Exact private input identity required")
    data = json.loads(raw)
    if (
        not isinstance(data, dict)
        or set(data) != INPUTS
        or type(data["schema_version"]) is not int
        or data["schema_version"] != 1
        or data["scope"] != SCOPE
        or data["public_source_commit"] != commit
        or any(
            not isinstance(data[k], str) or not HEX.fullmatch(data[k])
            for k in ("qualification_sha256", "baseline_sha256", "cron_sha256")
        )
        or not isinstance(data["prior_scope"], str)
        or len(data["prior_scope"]) > 65536
        or digest(data["prior_scope"].encode()) != data["baseline_sha256"]
    ):
        raise ValueError("Invalid disabled stage input")
    rows = validate_inventory(data["dependencies"])
    baseline = data["baseline_sha256"]
    forward = prepare_target_rehearsal(commit, baseline, rows, read)
    return Plan(
        commit, candidate, baseline, data["prior_scope"], rows, data["cron_sha256"], forward
    )


def _body(sql):
    if not sql.startswith(PREFIX) or not sql.endswith(ROLLBACK):
        raise ValueError("Invalid rehearsal boundary")
    return sql.removeprefix(PREFIX).removesuffix(ROLLBACK)


def _cron_guard(plan):
    return f"""DO $p01_cron$
BEGIN
 IF ({CRON}) IS DISTINCT FROM '{plan.cron}'
 THEN RAISE EXCEPTION 'P01_EXECUTOR_CRON_DRIFT'; END IF;
END $p01_cron$;
"""


def _inactive_guard():
    return f"""DO $p01_inactive$
BEGIN
 IF EXISTS (SELECT 1 FROM {TABLE})
 OR EXISTS (SELECT 1 FROM {BRONZE} WHERE source_profile='EODHD_CURRENT_EOD_V1')
 OR EXISTS (SELECT 1 FROM {EXECUTION} WHERE process_id LIKE 'B.EODHD.%')
 OR to_regprocedure('public.br_worker_claim_eodhd_v1(uuid,text)') IS NOT NULL
 OR to_regprocedure('br_worker_private.claim_eodhd_v1(uuid,text)') IS NOT NULL
 THEN RAISE EXCEPTION 'P01_EXECUTOR_NOT_INACTIVE'; END IF;
END $p01_inactive$;
"""


def _receipt_guard(receipt):
    return f"""DO $p01_receipt$
BEGIN
 IF ({STAGE_FINGERPRINT}) IS DISTINCT FROM '{receipt["installed"]}'
 OR {_hash(inventory_sql(preservation=True))} IS DISTINCT FROM '{receipt["preserved"]}'
 THEN RAISE EXCEPTION 'P01_EXECUTOR_RECEIPT_DRIFT'; END IF;
END $p01_receipt$;
"""


def _receipt(stdout, plan):
    # The target planner prints one set_config hash, followed by one JSON receipt.
    lines = stdout.strip().splitlines()
    if len(lines) != 2 or not HEX.fullmatch(lines[0]):
        raise ValueError("Unexpected stage receipt output")
    receipt = json.loads(lines[1])
    inverse = prepare_target_corrective(plan.commit, plan.prior, plan.baseline, plan.rows, receipt)
    if lines[0] != receipt["preserved"]:
        raise ValueError("Preservation receipt mismatch")
    return receipt, inverse


def execute(plan, *, authorize, run, before_commit):
    """Rehearse install AND inverse before a separately guarded commit.

    authorize must re-check exact protected owner/run/public/private identity
    and return literal True only if all checks pass.
    Run must fail on SQL error and not log private SQL or raw receipts.
    Any exception after before_commit requires reconciliation, never retry.
    """
    if authorize() is not True:
        raise ValueError("Protected authorization failed")
    body = _body(plan.forward)
    cron = _cron_guard(plan)
    receipt, inverse = _receipt(run(PREFIX + cron + body + cron + ROLLBACK), plan)
    guard = _receipt_guard(receipt) + _inactive_guard() + cron
    # Full target inverse runs against the transient installed stage; never commit it.
    rehearsal = PREFIX + cron + body + guard + _body(inverse) + cron + ROLLBACK
    checked, _ = _receipt(run(rehearsal), plan)
    if checked != receipt:
        raise ValueError("Forward/inverse rehearsal receipt drift")
    if authorize() is not True:
        raise ValueError("Protected authorization failed")
    before_commit()
    # Check receipt equality within the actual commit transaction, not only after.
    committed, _ = _receipt(run(PREFIX + cron + body + guard + "COMMIT;\n"), plan)
    if committed != receipt:
        raise ValueError("Committed stage receipt mismatch")
    verification = "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n" + guard
    if (
        run(verification + "SELECT 'P01_DISABLED_STAGE_READBACK_PASS';\n" + ROLLBACK).strip()
        != "P01_DISABLED_STAGE_READBACK_PASS"
    ):
        raise ValueError("Independent post-commit readback missing")
    # Bind the successful receipt to the private candidate AND exact source.
    # A caller may publish only this digest; raw fingerprint inputs stay private.
    evidence = json.dumps(
        {
            "commit": plan.commit,
            "candidate": plan.candidate,
            "receipt": receipt,
            "status": "DISABLED_STAGE_COMMITTED_READBACK_PASS",
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return receipt, digest(evidence.encode())
