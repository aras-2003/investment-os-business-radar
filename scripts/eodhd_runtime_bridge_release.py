"""Protected disabled P01 runtime bridge: pinned evidence and transactional receipt."""

import json
import re
from datetime import datetime

from scripts.check_eodhd_bridge import (
    ARTIFACTS,
    BRIDGE,
    PLAN,
    PLAN_ARTIFACTS,
    PLAN_ROLLBACK,
    ROLLBACK,
)
from scripts.eodhd_runtime_bridge import PRIVATE, PUBLIC, _block, prepare
from scripts.eodhd_stage_corrective import STAGE_FINGERPRINT
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "EODHD_RUNTIME_BRIDGE"
SCOPE = "EODHD_DISABLED_RUNTIME_BRIDGE_PRODUCTION_RELEASE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
STAGE_RECEIPT = "8d906617be2506171b37e6d65df28ca25eec8c4cae9dbfca8b8e3afbe50374e2"
REVIEWS = {"exact_source", "installed_stage", "runtime_boundary", "inverse", "inactive_only"}
FINGERPRINT = f"""SELECT encode(sha256(convert_to(jsonb_build_array(
 ({STAGE_FINGERPRINT}),
 (SELECT jsonb_agg(jsonb_build_array(s.sig,pg_get_functiondef(p.oid),
 pg_get_userbyid(p.proowner),p.proacl::text,p.prosecdef,p.proconfig) ORDER BY s.sig)
 FROM (VALUES ('{PRIVATE}'),('{PUBLIC}')) s(sig)
 JOIN pg_proc p ON p.oid=to_regprocedure(s.sig)))::text,'UTF8')),'hex')"""
DENIAL = """SET LOCAL ROLE service_role;
SET LOCAL request.jwt.claims='{"role":"service_role"}';
DO $probe$ BEGIN
 IF public.br_worker_claim_eodhd_v1('00000000-0000-4000-8000-000000000099',repeat('a',64))
    ->'allowed' IS DISTINCT FROM 'false'::jsonb THEN RAISE EXCEPTION 'P01_RUNTIME_DENIED_CLAIM'; END IF;
END $probe$;
RESET ROLE;
"""


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid runtime bridge commit")
    pins = {}
    for path in (PLAN, BRIDGE, ROLLBACK, PLAN_ROLLBACK):
        pins[path] = digest(read(commit, path))
        if pins[path] != (ARTIFACTS | PLAN_ARTIFACTS)[path]:
            raise ValueError("Runtime source drift")
    return digest(canonical({"commit": commit, "artifacts": pins, "scope": SCOPE}))


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(e, commit, candidate, now):
    if (
        e["scope"] != SCOPE
        or not SHA.fullmatch(commit)
        or e["commit"] != commit
        or not HEX.fullmatch(candidate)
        or e["candidate_sha256"] != candidate
        or not re.fullmatch(r"[a-z0-9]{20}", e["project_ref"])
        or e["activation_allowed"] is not False
        or e["transport_hold"] is not True
        or e["stage_scope"] != "CLAIM_BRIDGE_ONLY"
        or digest(canonical(e["stage_receipt"])) != STAGE_RECEIPT
        or any(
            not HEX.fullmatch(e[k])
            for k in ("cron_sha256", "masked_stage_sha256", "private_schema_sha256")
        )
    ):
        raise ValueError("Runtime bridge evidence binding")
    stamp = datetime.fromisoformat(e["reviewed_at"])
    reviews = e["reviews"]
    if (
        stamp.tzinfo is None
        or not 0 <= (now - stamp).total_seconds() <= 86400
        or not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(v, str) and v.strip() for v in reviews.values())
        or not isinstance(e["rulesets"], dict)
    ):
        raise ValueError("Runtime bridge review missing or stale")


def load_plan(e, commit):
    receipt = e["stage_receipt"]["receipt"]
    return prepare(
        commit,
        receipt["installed"],
        receipt["preserved"],
        e["cron_sha256"],
        e["masked_stage_sha256"],
        e["private_schema_sha256"],
    )


def _receipt(output):
    value = output.strip()
    if not HEX.fullmatch(value):
        raise ValueError("Unexpected bridge receipt")
    return value


def execute(plan, *, authorize, run, before_commit):
    if authorize() is not True:
        raise ValueError("Protected authorization failed")
    select = FINGERPRINT + ";\n"
    body = plan.setup + plan.forward + plan.verify + DENIAL + plan.verify
    receipt = _receipt(run(body + select + "ROLLBACK;\n"))
    guard = _block(
        f"IF ({FINGERPRINT}) IS DISTINCT FROM '{receipt}' "
        "THEN RAISE EXCEPTION 'P01_RUNTIME_RECEIPT_DRIFT'; END IF;"
    )
    if (
        _receipt(run(body + guard + select + plan.inverse + plan.restored + "ROLLBACK;\n"))
        != receipt
    ):
        raise ValueError("Runtime inverse receipt drift")
    if authorize() is not True:
        raise ValueError("Protected authorization failed")
    before_commit()
    if _receipt(run(body + guard + select + "COMMIT;\n")) != receipt:
        raise ValueError("Runtime commit receipt mismatch")
    if (
        _receipt(
            run(
                "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n"
                + plan.verify
                + guard
                + select
                + "ROLLBACK;\n"
            )
        )
        != receipt
    ):
        raise ValueError("Runtime readback mismatch")
    return digest(
        canonical(
            {
                "commit": plan.commit,
                "fingerprint": receipt,
                "status": "DISABLED_BRIDGE_COMMITTED_READBACK_PASS",
            }
        )
    )
