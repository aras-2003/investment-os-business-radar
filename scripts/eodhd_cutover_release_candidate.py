"""Protected executor candidate; no authority outside exact-main owner-approved CD."""

import json
import re
from datetime import date, datetime, timezone

from scripts.eodhd_all_atomic_cutover_candidate import GENERIC, LEGACY, NAMES_SQL, TICK, _block
from scripts.eodhd_emergency_stop_candidate import CLAIM
from scripts.release_evidence import SHA, digest, read_commit_file

HEX = re.compile(r"[0-9a-f]{64}")
SCOPE = "P01_EIGHT_ROUTE_CUTOVER_CANDIDATE_V1"
SOURCES = (
    "scripts/deploy_eodhd_cutover.py",
    "scripts/eodhd_cutover_quota_probe.ts",
    "scripts/eodhd_prod_quota_probe.py",
    "scripts/eodhd_emergency_stop_candidate.py",
    "scripts/eodhd_postcapture_hold_candidate.py",
    "scripts/eodhd_legacy_return_candidate.py",
    "scripts/eodhd_all_atomic_cutover_candidate.py",
    "scripts/eodhd_all_cutover_candidate.py",
    "scripts/eodhd_iuit_cutover_candidate.py",
    "scripts/eodhd_cutover_release_candidate.py",
    "business-radar/control-plane/orchestration/eodhd_plan_iuit_slot_v1.sql",
    "business-radar/control-plane/orchestration/eodhd_dispatch_iuit_v1.sql",
    "business-radar/control-plane/orchestration/eodhd_reconcile_iuit_v1.sql",
    "business-radar/control-plane/orchestration/tick_v6.sql",
)
REVIEWS = {
    "exact_hosted",
    "post_capture",
    "legacy_return",
    "gateway",
    "retention",
    "quota",
    "real_capture",
    "emergency_stop",
}
VOLATILE_QUOTA_FIELDS = {
    "quota_observed_at",
    "quota_counter_day",
    "quota_status",
    "quota_limit",
    "quota_reported_used",
    "local_reserved_today",
    "other_clients_quiesced",
}
SIGNATURES = ",".join(f"('{sig}')" for sig in (*GENERIC, TICK, LEGACY, CLAIM))
FINGERPRINT = f"""SELECT encode(sha256(convert_to(jsonb_build_array(
 (SELECT jsonb_agg(jsonb_build_array(s.sig,pg_get_functiondef(p.oid),
 pg_get_userbyid(p.proowner),p.proacl::text,p.prosecdef,p.proconfig) ORDER BY s.sig)
 FROM (VALUES {SIGNATURES}) s(sig) JOIN pg_proc p ON p.oid=to_regprocedure(s.sig)),
 (SELECT jsonb_agg(jsonb_build_array(name,decrypted_secret) ORDER BY name)
 FROM vault.decrypted_secrets WHERE name IN ({NAMES_SQL})))::text,'UTF8')),'hex')"""


def candidate_digest(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid source commit")
    value = {
        "commit": commit,
        "scope": SCOPE,
        "sources": {p: digest(read(commit, p)) for p in SOURCES},
    }
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def release_identity(evidence):
    """Bind approval to the complete private evidence, including target and input pins."""
    if not isinstance(evidence, dict):
        raise ValueError("Invalid P01 evidence")
    return digest(json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode())


def validate_evidence(evidence, commit, candidate, approved_identity, now):
    if (
        not isinstance(evidence, dict)
        or not SHA.fullmatch(commit)
        or not HEX.fullmatch(candidate)
        or not HEX.fullmatch(approved_identity)
        or release_identity(evidence) != approved_identity
        or evidence.get("action") not in {"ACTIVATE", "HOLD", "EMERGENCY_STOP"}
        or (
            evidence.get("action") == "ACTIVATE"
            and (
                evidence.get("private_stage_status") != "ISOLATED_COPY_HOSTED_VAULT_PASS"
                or evidence.get("quota_probe_status")
                != "EXACT_HOSTED_PROD_PROBE_LIFECYCLE_TEST_PASS"
                or evidence.get("prod_account_window_attested") is not True
            )
        )
        or evidence.get("scope") != SCOPE
        or evidence.get("commit") != commit
        or evidence.get("candidate_sha256") != candidate
        or not re.fullmatch(r"[a-z0-9]{20}", evidence.get("project_ref", ""))
        or not re.fullmatch(r"[a-z0-9]{20}", evidence.get("test_project_ref", ""))
        or evidence["project_ref"] == evidence["test_project_ref"]
        or evidence.get("test_status") != "EXACT_HOSTED_FORWARD_INVERSE_PASS"
        or evidence.get("post_capture_status") != "HOSTED_HOLD_AND_LEGACY_RETURN_PASS"
        or evidence.get("real_capture_status") != "EIGHT_CAPTURE_SILVER_HOLD_PASS"
        or evidence.get("emergency_stop_status") != "HOSTED_EIGHT_REQUESTED_FAILED_STOP_PASS"
        or evidence.get("gateway_status") != "REAL_GATEWAY_VERIFIED"
        or evidence.get("retention_status") != "EIGHT_APPROVED"
        or bool(VOLATILE_QUOTA_FIELDS.intersection(evidence))
        or any(
            not HEX.fullmatch(evidence.get(k, ""))
            for k in ("baseline", "receipt", "cron", "input_pin", "real_capture_receipt")
        )
    ):
        raise ValueError("P01 evidence identity")
    reviewed = datetime.fromisoformat(evidence["reviewed_at"])
    reviews = evidence.get("reviews")
    if (
        reviewed.tzinfo is None
        or not 0 <= (now - reviewed).total_seconds() <= 86400
        or not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(v, str) and v.strip() for v in reviews.values())
    ):
        raise ValueError("P01 evidence freshness or review")


def validate_live_quota(quota, now):
    """Check a fresh provider/local observation obtained after approval."""
    if not isinstance(quota, dict):
        raise ValueError("P01 quota observation")
    quota_at = datetime.fromisoformat(quota["quota_observed_at"])
    quota_day = date.fromisoformat(quota["quota_counter_day"])
    if (
        quota_at.tzinfo is None
        or not 0 <= (now - quota_at).total_seconds() <= 120
        or quota_at.astimezone(timezone.utc).date() != now.astimezone(timezone.utc).date()
        or type(quota.get("quota_limit")) is not int
        or quota.get("quota_status") != "ACCOUNT_QUOTA_OBSERVED"
        or quota.get("other_clients_quiesced") is not True
        or type(quota.get("quota_reported_used")) is not int
        or type(quota.get("local_reserved_today")) is not int
        or not 0 <= quota["quota_reported_used"] <= 9007199254740991
        or not 0 <= quota["local_reserved_today"] <= 20
        or quota_day > quota_at.astimezone(timezone.utc).date()
    ):
        raise ValueError("P01 quota observation")
    used = (
        quota["quota_reported_used"] if quota_day == quota_at.astimezone(timezone.utc).date() else 0
    )
    # Reservations can be unconsumed while other clients already spent quota.
    # Without exact overlap evidence, conservatively count both.
    if min(20, quota["quota_limit"]) - used - quota["local_reserved_today"] < 16:
        raise ValueError("P01 quota insufficient")


def _receipt(output):
    lines = output.strip().splitlines()
    if not lines or not HEX.fullmatch(lines[-1]):
        raise ValueError("P01 receipt missing")
    return lines[-1]


def _quota_guard(quota):
    """Lock the local ledger and reject changes since the trusted observation."""
    observed_at = datetime.fromisoformat(quota["quota_observed_at"]).astimezone(timezone.utc)
    observed_day = observed_at.date()
    reserved = quota["local_reserved_today"]
    return (
        "LOCK TABLE investment_os_internal.eodhd_quota_daily IN SHARE ROW EXCLUSIVE MODE;\n"
        + _block(
            f"IF (clock_timestamp() AT TIME ZONE 'UTC')::date IS DISTINCT FROM DATE '{observed_day}' "
            f"OR clock_timestamp() < TIMESTAMPTZ '{observed_at.isoformat()}' "
            f"OR clock_timestamp() > TIMESTAMPTZ '{observed_at.isoformat()}' + INTERVAL '120 seconds' "
            "OR (SELECT coalesce(max(reserved_calls),0) "
            "FROM investment_os_internal.eodhd_quota_daily "
            f"WHERE quota_date=DATE '{observed_day}') IS DISTINCT FROM {reserved} "
            "THEN RAISE EXCEPTION 'P01_QUOTA_DRIFT'; END IF;"
        )
    )


def plan_identity(forward, inverse):
    """Identify the exact SQL pair presented to the authorization boundary."""
    if not isinstance(forward, str) or not isinstance(inverse, str) or not forward or not inverse:
        raise ValueError("Invalid P01 plan")
    value = {
        "scope": SCOPE,
        "forward": digest(forward.encode()),
        "inverse": digest(inverse.encode()),
    }
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def approval_identity(evidence_id, sql_id):
    """Bind the owner approval to evidence and the exact SQL pair."""
    if not HEX.fullmatch(evidence_id) or not HEX.fullmatch(sql_id):
        raise ValueError("Invalid P01 approval identity")
    return digest(
        json.dumps(
            {"scope": SCOPE, "evidence": evidence_id, "plan": sql_id},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    )


def verify(repo, commit, run_id):
    from scripts.release_evidence import verify_main

    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def _execute_candidate(plan, *, authorize, read_quota, clock, run, before_commit):
    """Rehearse both directions, reauthorize, commit once and verify readback.

    This callback interface alone is not a protected release boundary.
    """
    forward, inverse = plan.forward, plan.inverse
    identity = plan_identity(forward, inverse)
    if authorize(identity) is not True:
        raise ValueError("P01 authorization")
    select = FINGERPRINT + ";\n"
    first = _receipt(run(forward + select + "ROLLBACK;\n"))
    guard = _block(
        f"IF ({FINGERPRINT}) IS DISTINCT FROM '{first}' "
        "THEN RAISE EXCEPTION 'P01_CUTOVER_RECEIPT_DRIFT'; END IF;"
    )
    if _receipt(run(forward + guard + select + inverse + "ROLLBACK;\n")) != first:
        raise ValueError("P01 inverse receipt drift")
    if authorize(identity) is not True:
        raise ValueError("P01 authorization expired")
    quota = read_quota()
    validate_live_quota(quota, clock())
    before_commit()
    if _receipt(run(forward + _quota_guard(quota) + guard + select + "COMMIT;\n")) != first:
        raise ValueError("P01 committed receipt drift")
    if _receipt(run("BEGIN READ ONLY;\n" + guard + select + "ROLLBACK;\n")) != first:
        raise ValueError("P01 readback drift")
    return first


def execute_candidate(
    plan,
    *,
    evidence,
    commit,
    authorize,
    read_quota,
    clock,
    run,
    before_commit,
    read=read_commit_file,
):
    """Bind the candidate SQL pair to validated evidence for both approval checks.

    The caller must enforce protected-environment approval, exact-main provenance,
    and connection identity; callbacks alone are not a production boundary.
    """
    snapshot = json.loads(json.dumps(evidence, sort_keys=True, separators=(",", ":")))
    evidence_id = release_identity(snapshot)
    candidate = candidate_digest(commit, read=read)

    def authorize_bound(sql_id):
        validate_evidence(snapshot, commit, candidate, evidence_id, clock())
        approval = approval_identity(evidence_id, sql_id)
        return authorize(approval)

    return _execute_candidate(
        plan,
        authorize=authorize_bound,
        read_quota=read_quota,
        clock=clock,
        run=run,
        before_commit=before_commit,
    )
