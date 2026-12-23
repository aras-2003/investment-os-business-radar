"""Draft protected CD adapter for the eight-route price cutover and recovery."""

import argparse
import base64
import json
import os
import re
import secrets
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener

from scripts import eodhd_cutover_release_candidate as release
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.eodhd_all_atomic_cutover_candidate import (
    TICKERS,
    Cutover,
    make_candidate,
    route_config,
)
from scripts.eodhd_emergency_stop_candidate import make_emergency_stop
from scripts.eodhd_postcapture_hold_candidate import make_hold
from scripts.eodhd_prod_quota_probe import SLUG, temporary_probe
from scripts.eodhd_runtime_bridge import _block
from scripts.release_evidence import api, digest, read_commit_file
from scripts.release_packages import unwrap_evidence

PACKAGE = "EODHD_CUTOVER"
BASE = "business-radar/control-plane/orchestration/"
LOCAL_QUOTA = """SELECT coalesce(max(reserved_calls),0)
FROM investment_os_internal.eodhd_quota_daily
WHERE quota_date=(clock_timestamp() AT TIME ZONE 'UTC')::date;"""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Quota probe redirect")


def validate_stage_payload(raw):
    """Only public gateway anon JWT and opaque reviewed retention digests cross COPY."""
    value = json.loads(raw)
    if (
        not isinstance(value, dict)
        or set(value) != {"project_url", "anon_jwt", "retention"}
        or value["project_url"] != "https://tywxkbbrgjpiqzgzqqoy.supabase.co"
        or not isinstance(value["retention"], dict)
        or set(value["retention"]) != {ticker.lower() for ticker in TICKERS}
        or not all(
            isinstance(v, str) and release.HEX.fullmatch(v) for v in value["retention"].values()
        )
    ):
        raise ValueError("P01 staged input scope")
    jwt = value["anon_jwt"]
    if (
        not isinstance(jwt, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", jwt)
        or len(jwt) > 2048
    ):
        raise ValueError("P01 staged input gateway format")
    part = jwt.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    if (
        not isinstance(claims, dict)
        or claims.get("role") != "anon"
        or claims.get("ref") != "tywxkbbrgjpiqzgzqqoy"
    ):
        raise ValueError("P01 staged input must be publishable anon JWT")


def render_probe(nonce, expires_at):
    """Render the exact ephemeral account diagnostic without copying provider credentials."""
    if not re.fullmatch(r"[a-f0-9]{48}", nonce) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?\+00:00", expires_at
    ):
        raise ValueError("P01 invalid probe identity")
    datetime.fromisoformat(expires_at)
    template = Path(__file__).with_name("eodhd_cutover_quota_probe.ts").read_text()
    if template.count("__P01_NONCE__") != 1 or template.count("__P01_EXPIRES__") != 1:
        raise ValueError("P01 probe template drift")
    return template.replace("__P01_NONCE__", nonce).replace("__P01_EXPIRES__", expires_at)


def stage_input(plan, raw, pin):
    """Use COPY data (not SQL literals) for private input, under the cutover lock."""
    if not isinstance(raw, str) or not 0 < len(raw.encode()) <= 8192:
        raise ValueError("Invalid private input")
    validate_stage_payload(raw)
    if digest(raw.encode()) != pin:
        raise ValueError("Private input pin mismatch")
    gateway = route_config(pin)
    if plan.forward.count(gateway) != 1:
        raise ValueError("Unexpected gateway location")
    stage = (
        _block(
            "IF current_setting('log_statement') NOT IN ('none','ddl') "
            "OR current_setting('log_parameter_max_length_on_error') <> '0' "
            "OR current_setting('log_min_duration_statement') <> '-1' "
            "THEN RAISE EXCEPTION 'P01_STAGE_LOGGING_DRIFT'; END IF; "
            "IF EXISTS (SELECT 1 FROM vault.secrets WHERE name='br_p01_eodhd_cutover_input_v1') "
            "THEN RAISE EXCEPTION 'P01_INPUT_ALREADY_STAGED'; END IF;"
        )
        + """CREATE TEMP TABLE p01_cutover_input(raw_hex text) ON COMMIT DROP;
COPY pg_temp.p01_cutover_input(raw_hex) FROM STDIN;
"""
        + raw.encode().hex()
        + "\n\\.\n"
        + """SELECT vault.create_secret(
    convert_from(decode(raw_hex,'hex'),'UTF8'),'br_p01_eodhd_cutover_input_v1')
FROM pg_temp.p01_cutover_input;
TRUNCATE pg_temp.p01_cutover_input;
"""
    )
    cleanup = "DELETE FROM vault.secrets WHERE name='br_p01_eodhd_cutover_input_v1';\n"
    return Cutover(plan.forward.replace(gateway, stage + gateway + cleanup), plan.inverse)


def build_plan(evidence, commit, read=read_commit_file):
    action = evidence["action"]
    tick = read(commit, BASE + "tick_v6.sql").decode()
    common = dict(legacy_def=evidence["legacy_def"], cron=evidence["cron"])
    if action == "ACTIVATE":
        plan = make_candidate(
            **common,
            previous_tick=evidence["previous_tick"],
            plan=read(commit, BASE + "eodhd_plan_iuit_slot_v1.sql").decode(),
            dispatch=read(commit, BASE + "eodhd_dispatch_iuit_v1.sql").decode(),
            reconcile=read(commit, BASE + "eodhd_reconcile_iuit_v1.sql").decode(),
            tick=tick,
            baseline=evidence["baseline"],
            receipt=evidence["receipt"],
            input_pin=evidence["input_pin"],
        )
        return stage_input(plan, evidence["cutover_input"], evidence["input_pin"])
    if action == "EMERGENCY_STOP":
        return make_emergency_stop(
            **common, tick=tick, wake=evidence["wake"], route=evidence["route"]
        )
    if action == "HOLD":
        return make_hold(
            **common, previous_tick=evidence["previous_tick"], tick=tick, wake=evidence["wake"]
        )
    if action == "RETURN_LEGACY":
        if evidence.get("legacy_operational_status") != "READY_FOR_LEGACY_RETURN":
            raise ValueError("Legacy recovery unavailable")
        # Do not silently restore a known-unhealthy legacy scheduler.
        raise ValueError("Legacy recovery requires scheduler qualification")
    raise ValueError("Invalid P01 action")


def approval_id(evidence, plan):
    if isinstance(plan, Cutover):
        return release.approval_identity(
            release.release_identity(evidence), release.plan_identity(plan.forward, plan.inverse)
        )
    return digest(
        json.dumps(
            {
                "scope": release.SCOPE,
                "evidence": release.release_identity(evidence),
                "corrective_sql": digest(plan.encode()),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    )


def probe_request(evidence, nonce):
    """Use only the staged PROD gateway and a freshly generated private nonce."""
    project = evidence["project_ref"]
    raw = evidence["cutover_input"]
    validate_stage_payload(raw)
    jwt = json.loads(raw)["anon_jwt"]
    if (
        evidence.get("prod_account_window_attested") is not True
        or project != "tywxkbbrgjpiqzgzqqoy"
        or project == evidence["test_project_ref"]
        or not re.fullmatch(r"[a-f0-9]{48}", nonce)
    ):
        raise ValueError("Invalid PROD quota probe inputs")
    payload = jwt.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    if (
        type(claims.get("exp")) is not int
        or claims["exp"] <= datetime.now(timezone.utc).timestamp() + 120
    ):
        raise ValueError("Expired PROD gateway identity")
    return Request(
        f"https://{project}.supabase.co/functions/v1/{SLUG}",
        data=b"{}",
        method="POST",
        headers={
            "Authorization": "Bearer " + jwt,
            "apikey": jwt,
            "Content-Type": "application/json",
            "x-p01-probe": nonce,
        },
    )


def read_quota(evidence, env, nonce, open_request=None, run=psql):
    open_request = open_request or build_opener(NoRedirect()).open
    with open_request(probe_request(evidence, nonce), timeout=12) as result:
        if result.status != 200:
            raise ValueError("Quota probe unavailable")
        body = result.read(4097)
    if len(body) > 4096:
        raise ValueError("Oversize quota probe response")
    raw = json.loads(body)
    if (
        not isinstance(raw, dict)
        or set(raw)
        != {
            "status",
            "observed_at",
            "counter_day",
            "used",
            "limit",
            "remaining",
            "provider_data_requests",
        }
        or raw["status"] != "ACCOUNT_QUOTA_OBSERVED"
        or type(raw["provider_data_requests"]) is not int
        or raw["provider_data_requests"] != 0
    ):
        raise ValueError("Invalid quota probe response")
    return dict(
        quota_status=raw["status"],
        quota_observed_at=raw["observed_at"],
        quota_counter_day=raw["counter_day"],
        quota_limit=raw["limit"],
        quota_reported_used=raw["used"],
        local_reserved_today=int(run(env, LOCAL_QUOTA)),
        other_clients_quiesced=True,
    )


def observe_prod_quota(evidence, env, authorize):
    """Query PROD in a short-lived diagnostic, removed before the SQL commit."""
    nonce = secrets.token_hex(24)
    expires = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    probe_request(evidence, nonce)  # Validate target/auth before any Edge mutation.
    source = render_probe(nonce, expires)
    print("P01 QUOTA DIAGNOSTIC: START; reconcile if cleanup is unconfirmed", flush=True)
    with temporary_probe(
        evidence["project_ref"], source, os.environ["BR_PROD_EDGE_ACCESS_TOKEN"], authorize
    ):
        quota = read_quota(evidence, env, nonce)
    print("P01 QUOTA DIAGNOSTIC: REMOVED; target absence verified", flush=True)
    if not authorize():
        raise ValueError("P01 authorization changed after probe")
    return quota


def owner_approved(identity):
    if protection_main(["--approved"]):
        return False
    repo, run_id = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"]
    reviews = json.loads(api(repo, f"actions/runs/{run_id}/approvals"))
    return (
        sum(
            row.get("state") == "approved"
            and row.get("user", {}).get("login") == repo.split("/")[0]
            and any(env.get("name") == "production" for env in row.get("environments", []))
            and row.get("comment", "").strip() == f"{PACKAGE} {identity}"
            for row in reviews
        )
        == 1
    )


def execute_corrective(plan, *, authorize, run, before_commit):
    if not authorize():
        raise ValueError("P01 corrective authorization")
    select = release.FINGERPRINT + ";\n"
    expected = release._receipt(run(plan + select + "ROLLBACK;\n"))
    guard = _block(
        f"IF ({release.FINGERPRINT}) IS DISTINCT FROM '{expected}' "
        "THEN RAISE EXCEPTION 'P01_CORRECTIVE_DRIFT'; END IF;"
    )
    if not authorize():
        raise ValueError("P01 corrective approval expired")
    before_commit()
    if release._receipt(run(plan + guard + select + "COMMIT;\n")) != expected:
        raise ValueError("P01 corrective readback drift")
    if release._receipt(run("BEGIN READ ONLY;\n" + guard + select + "ROLLBACK;\n")) != expected:
        raise ValueError("P01 corrective final readback drift")
    return expected


def main(approval_identity_only=False):
    write_started = False

    def clock():
        return datetime.now(timezone.utc)

    def before_commit():
        nonlocal write_started
        write_started = True

    try:
        if os.environ["BR_RELEASE_PACKAGE"] != PACKAGE:
            return 1
        commit, candidate = os.environ["GITHUB_SHA"], os.environ["CANDIDATE_SHA256"]
        # Exact private evidence is required before any protected connection.
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        if release.candidate_digest(commit) != candidate:
            raise ValueError("P01 exact source drift")
        evidence_id = release.release_identity(evidence)
        release.validate_evidence(evidence, commit, candidate, evidence_id, clock())
        if evidence["project_ref"] != "tywxkbbrgjpiqzgzqqoy":
            raise ValueError("Unexpected PROD target")
        plan = build_plan(evidence, commit)
        identity = approval_id(evidence, plan)
        if approval_identity_only:
            print(f"{PACKAGE} {identity}")
            return 0
        if not owner_approved(identity):
            raise ValueError("P01 missing exact protected approval")
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            if (
                psql(env, "SELECT current_user='postgres' AND current_database()='postgres';")
                != "t"
            ):
                raise ValueError("Unexpected target")

            def authorize():
                release.validate_evidence(evidence, commit, candidate, evidence_id, clock())
                return owner_approved(identity)

            if isinstance(plan, Cutover):
                receipt = release.execute_candidate(
                    plan,
                    evidence=evidence,
                    commit=commit,
                    authorize=lambda bound: bound == identity and authorize(),
                    read_quota=lambda: observe_prod_quota(evidence, env, authorize),
                    clock=clock,
                    run=lambda sql: psql(env, sql),
                    before_commit=before_commit,
                )
            else:
                receipt = execute_corrective(
                    plan,
                    authorize=authorize,
                    run=lambda sql: psql(env, sql),
                    before_commit=before_commit,
                )
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print(
            "BLOCKED: P01 outcome requires reconciliation; no automatic retry"
            if write_started
            else "BLOCKED: P01 authorization, quota or rehearsal failed"
        )
        return 1
    print(f"P01 {evidence['action']} COMMITTED READBACK SHA256: {receipt}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approval-identity", action="store_true")
    raise SystemExit(main(parser.parse_args().approval_identity))
