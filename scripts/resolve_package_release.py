"""Resolve authoritative main CI and package identity without manual hashes."""

import json
import os
import subprocess
import time
from pathlib import Path

from scripts.bls_release_identity import resolve_preflight
from scripts.build_nbp_cutover import make_candidate
from scripts.release_evidence import RUN_ID, SHA, api, digest
from scripts.release_packages import require_package

CI_POLLS = 19
CI_POLL_SECONDS = 5
PENDING_CI_STATES = {"queued", "in_progress", "requested", "waiting", "pending"}


def exact_ci_rows(rows, repo, commit):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid commit")
    return [
        row
        for row in rows
        if row.get("head_sha") == commit
        and row.get("head_branch") == "main"
        and row.get("event") == "push"
        and row.get("path") == ".github/workflows/architecture-ci.yml"
        and row.get("repository", {}).get("full_name") == repo
        and row.get("head_repository", {}).get("full_name") == repo
        and RUN_ID.fullmatch(str(row.get("id")))
    ]


def select_run(rows, repo, commit):
    matches = [
        row
        for row in exact_ci_rows(rows, repo, commit)
        if row.get("status") == "completed" and row.get("conclusion") == "success"
    ]
    if not matches:
        raise ValueError("No successful exact-main CI")
    return str(max(matches, key=lambda row: int(row["id"]))["id"])


def resolve_ci_run(repo, commit):
    """Wait only for the current main's pending CI; never retry failed CI."""
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid commit")
    endpoint = (
        "actions/workflows/architecture-ci.yml/runs?"
        f"head_sha={commit}&event=push&branch=main&per_page=100"
    )
    for attempt in range(CI_POLLS):
        rows = exact_ci_rows(json.loads(api(repo, endpoint))["workflow_runs"], repo, commit)
        if rows:
            latest = max(rows, key=lambda row: int(row["id"]))
            status = latest.get("status")
            if status == "completed":
                if latest.get("conclusion") != "success":
                    raise ValueError("Exact-main CI failed")
                return str(latest["id"])
            if status not in PENDING_CI_STATES:
                raise ValueError("Unexpected exact-main CI state")
        if attempt + 1 < CI_POLLS:
            if attempt == 0:
                print("WAIT: exact-main CI has not completed; polling bounded read-only API")
            time.sleep(CI_POLL_SECONDS)
    raise ValueError("Exact-main CI wait exhausted")


def resolve(repo, commit, package):
    require_package(package)
    run_id = resolve_ci_run(repo, commit)
    if package == "NBP":
        return run_id, "", digest(make_candidate(commit)), ""
    if package == "NBP_DAILY_CORE":
        from scripts.nbp_daily_core_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "NBP_DAILY_ACTIVATION":
        from scripts.nbp_daily_activation_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "BLS_CURRENT_ACTIVATION":
        from scripts.bls_current_activation_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "NBP_HISTORY":
        from scripts.nbp_history_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "BRONZE":
        from scripts.shared_bronze_release import make_forward

        return run_id, "", digest(make_forward(commit).encode()), ""
    if package == "BLS_HISTORY":
        from scripts.bls_history_replay import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "SHARED_FINALIZER":
        from scripts.shared_finalizer_release import CANDIDATE_SHA256

        return run_id, "", CANDIDATE_SHA256, ""
    if package == "BLS_SILVER":
        from scripts.bls_silver_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "BLS_GOLD":
        from scripts.bls_gold_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "TREASURY":
        from scripts.treasury_core_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "DOL_EDGE":
        from scripts.dol_edge_release import CANDIDATE_SHA256

        return run_id, "", CANDIDATE_SHA256, ""
    if package == "SHARED_SCHEDULER":
        from scripts.shared_scheduler_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "BRONZE_SCOPE_V5":
        from scripts.bronze_scope_v5_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "TREASURY_EDGE":
        from scripts.treasury_edge_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "EODHD_CUTOVER":
        from scripts.eodhd_cutover_release_candidate import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "EODHD_QUOTA_EDGE":
        from scripts.eodhd_quota_edge_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "EODHD_DIRECT_EDGE":
        from scripts.eodhd_direct_edge_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "EODHD_DIRECT_SQL":
        from scripts.eodhd_direct_sql_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "EODHD_EDGE":
        from scripts.eodhd_edge_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "EODHD_RUNTIME_BRIDGE":
        from scripts.eodhd_runtime_bridge_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "TREASURY_BRIDGE":
        from scripts.treasury_bridge_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "TREASURY_ROUTE":
        from scripts.treasury_route_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "TREASURY_SMOKE":
        from scripts.treasury_smoke_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "TREASURY_GOLD":
        from scripts.treasury_gold_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "TREASURY_FINALIZER_V3":
        from scripts.treasury_finalizer_v3_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "TREASURY_TICK_V5_ACTIVATION":
        from scripts.treasury_tick_v5_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "TREASURY_H15":
        from scripts.treasury_h15_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "TREASURY_SILVER":
        from scripts.treasury_silver_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "TREASURY_WARSAW_ACTIVATION":
        from scripts.treasury_warsaw_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "SHARED_TICK_V3":
        from scripts.shared_tick_v3_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "DOL_GOLD":
        from scripts.dol_gold_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "DOL_HISTORY":
        from scripts.dol_history_release_inputs import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "DOL":
        from scripts.dol_activation_release import CANDIDATE_SHA256

        return run_id, "", CANDIDATE_SHA256, ""
    if package == "ETFIQ_DR04_PARSER":
        from scripts.etfiq_dr04_parser_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""

    if package == "P07_ARCHIVE_FAULT_ISOLATION":
        from scripts.p07_archive_fault_isolation_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""

    if package == "P07_BLS_P0_LINEAGE":
        from scripts.p07_bls_p0_lineage_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""

    if package == "P07_DISPATCH_GLOBAL_MANIFEST":
        from scripts.p07_dispatch_global_manifest_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""

    if package == "P07_SOURCE_LOCAL_BUSY":
        from scripts.p07_source_local_busy_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""

    if package == "P05_TREASURY_HOLIDAY":
        from scripts.p05_treasury_holiday_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""

    if package == "ETFIQ_RECOVERY_INSTALL":
        from scripts.etfiq_recovery_install import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "ETFIQ_RECOVERY_REHEARSAL":
        from scripts.etfiq_recovery_rehearsal import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "ETFIQ_STAGE":
        from scripts.etfiq_stage_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package in {"ETFIQ_ACTIVATION", "ETFIQ_STOP", "ETFIQ_TEST_TRANSFER", "ETFIQ_TEST_RESTORE"}:
        from scripts.etfiq_activation_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "SEC_STAGE":
        from scripts.sec_stage_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "SEC_RUNTIME_STAGE":
        from scripts.sec_runtime_stage_release import candidate_digest

        return run_id, "", candidate_digest(commit), ""
    if package == "EODHD_STAGE":
        from scripts.eodhd_stage_identity import resolve_preflight as resolve_eodhd_preflight

        private, candidate, preflight = resolve_eodhd_preflight(repo, commit)
        return run_id, private, candidate, preflight
    private, candidate, preflight = resolve_preflight(repo, commit)
    return run_id, private, candidate, preflight


def main():
    try:
        if os.environ.get("BR_RELEASE_MODE", "verify") not in {"verify", "deploy"}:
            raise ValueError("unsupported public verification mode")
        run_id, private, candidate, preflight = resolve(
            os.environ["GITHUB_REPOSITORY"],
            os.environ["GITHUB_SHA"],
            os.environ["BR_RELEASE_PACKAGE"],
        )
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write(f"ci_run_id={run_id}\ncandidate_sha256={candidate}\n")
            output.write(f"private_sha={private}\npreflight_run_id={preflight}\n")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print("BLOCKED: RELEASE_IDENTITY_OR_EXACT_MAIN_CI_NOT_READY")
        return 1
    print(f"Resolved CI {run_id}, candidate SHA256 {candidate}")
    if preflight:
        print(f"Protected preflight {preflight}, private main {private}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
