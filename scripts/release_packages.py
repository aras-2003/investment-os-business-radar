"""Explicit allowlist for protected package promotion; never execute arbitrary paths."""

import json
import re

# Add a package only after its artifact verifier and executor are reviewed.
PACKAGES = {
    "NBP": "NBP_PRODUCTION_RELEASE_V1",
    "NBP_HISTORY": "NBP_HISTORY_PRODUCTION_RELEASE_V1",
    "NBP_DAILY_CORE": "NBP_DAILY_DISABLED_CORE_PRODUCTION_RELEASE_V1",
    "NBP_DAILY_ACTIVATION": "NBP_DAILY_ACTIVATION_PRODUCTION_RELEASE_V1",
    "BLS": "BLS_PRODUCTION_RELEASE_V1",
    "BLS_CURRENT_ACTIVATION": "BLS_CURRENT_ACTIVATION_PRODUCTION_RELEASE_V1",
    "BRONZE": "BRONZE_PRODUCTION_RELEASE_V1",
    "BRONZE_SCOPE_V5": "BRONZE_SCOPE_V5_PRODUCTION_RELEASE_V1",
    "BLS_HISTORY": "BLS_HISTORY_PRODUCTION_RELEASE_V1",
    "BLS_SILVER": "BLS_SILVER_PRODUCTION_RELEASE_V1",
    "BLS_GOLD": "BLS_GOLD_PRODUCTION_RELEASE_V1",
    "SHARED_FINALIZER": "SHARED_FINALIZER_PRODUCTION_RELEASE_V1",
    "TREASURY": "TREASURY_DISABLED_CORE_PRODUCTION_RELEASE_V1",
    "SHARED_SCHEDULER": "SHARED_SCHEDULER_DISABLED_PRODUCTION_RELEASE_V1",
    "DOL_EDGE": "DOL_EDGE_TRANSPORT_PRODUCTION_RELEASE_V1",
    "DOL": "DOL_SQL_ACTIVATION_PRODUCTION_RELEASE_V1",
    "DOL_HISTORY": "DOL_HISTORY_PRODUCTION_RELEASE_V1",
    "DOL_GOLD": "DOL_HISTORY_GOLD_PRODUCTION_RELEASE_V1",
    "TREASURY_EDGE": "TREASURY_EDGE_TRANSPORT_PRODUCTION_RELEASE_V1",
    "TREASURY_BRIDGE": "TREASURY_DISABLED_CLAIM_BRIDGE_PRODUCTION_RELEASE_V1",
    "TREASURY_ROUTE": "TREASURY_DISABLED_ROUTE_PRODUCTION_RELEASE_V1",
    "TREASURY_SMOKE": "TREASURY_ONE_SHOT_PRODUCTION_SMOKE_V1",
    "TREASURY_WARSAW_ACTIVATION": "TREASURY_WARSAW_ACTIVATION_PRODUCTION_RELEASE_V1",
    "TREASURY_SILVER": "TREASURY_SILVER_PRODUCTION_RELEASE_V1",
    "TREASURY_GOLD": "TREASURY_GOLD_CONTEXT_PRODUCTION_RELEASE_V1",
    "TREASURY_FINALIZER_V3": "TREASURY_FINALIZER_V3_DISABLED_PRODUCTION_RELEASE_V1",
    "TREASURY_TICK_V5_ACTIVATION": "TREASURY_TICK_V5_ACTIVATION_PRODUCTION_RELEASE_V1",
    "TREASURY_H15": "TREASURY_H15_PRODUCTION_RELEASE_V1",
    "SHARED_TICK_V3": "SHARED_TICK_V3_DISABLED_PRODUCTION_RELEASE_V1",
    "ETFIQ_STAGE": "ETFIQ_DISABLED_STAGE_PRODUCTION_RELEASE_V1",
    "ETFIQ_DR04_PARSER": "ETFIQ_DR04_PARSER_PRODUCTION_REPAIR_V1",
    "P07_ARCHIVE_FAULT_ISOLATION": "P07_ARCHIVE_FAULT_ISOLATION_V1",
    "P07_BLS_P0_LINEAGE": "P07_BLS_P0_LINEAGE_V1",
    "P07_DISPATCH_GLOBAL_MANIFEST": "P07_DISPATCH_GLOBAL_MANIFEST_V1",
    "P07_SOURCE_LOCAL_BUSY": "P07_SOURCE_LOCAL_BUSY_V1",
    "P05_TREASURY_HOLIDAY": "P05_TREASURY_HOLIDAY_V1",
    "ETFIQ_RECOVERY_INSTALL": "ETFIQ_RECOVERY_ATOMIC_INSTALL_V1",
    "ETFIQ_RECOVERY_REHEARSAL": "ETFIQ_RECOVERY_ROLLBACK_ONLY_REHEARSAL_V1",
    "ETFIQ_ACTIVATION": "ETFIQ_ACTIVATION_PRODUCTION_RELEASE_V1",
    "ETFIQ_STOP": "ETFIQ_STOP_PRODUCTION_RELEASE_V1",
    "ETFIQ_TEST_TRANSFER": "ETFIQ_TEST_TRANSFER_PRODUCTION_RELEASE_V1",
    "ETFIQ_TEST_RESTORE": "ETFIQ_TEST_RESTORE_PRODUCTION_RELEASE_V1",
    "SEC_STAGE": "SEC_DISABLED_SCHEMA_STAGE_PRODUCTION_RELEASE_V1",
    "SEC_RUNTIME_STAGE": "SEC_DISABLED_RUNTIME_STAGE_PRODUCTION_RELEASE_V1",
    "EODHD_CUTOVER": "P01_EIGHT_ROUTE_CUTOVER_CANDIDATE_V1",
    "EODHD_QUOTA_EDGE": "EODHD_DISABLED_QUOTA_EDGE_PRODUCTION_RELEASE_V1",
    "EODHD_DIRECT_EDGE": "EODHD_DISABLED_DIRECT_EDGE_PRODUCTION_RELEASE_V1",
    "EODHD_DIRECT_SQL": "EODHD_DISABLED_DIRECT_SQL_PRODUCTION_RELEASE_V1",
    "EODHD_EDGE": "EODHD_DISABLED_CLAIM_ONLY_EDGE_PRODUCTION_RELEASE_V1",
    "EODHD_RUNTIME_BRIDGE": "EODHD_DISABLED_RUNTIME_BRIDGE_PRODUCTION_RELEASE_V1",
    "EODHD_STAGE": "EODHD_DISABLED_SCHEMA_STAGE_PRODUCTION_RELEASE_V1",
}


def require_package(package):
    if package not in PACKAGES:
        raise ValueError("Unadmitted release package")
    return package


def unwrap_evidence(raw, package, commit, candidate):
    """One protected evidence slot; exact package identity prevents cross-release reuse."""
    require_package(package)
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or not re.fullmatch(r"[0-9a-f]{64}", candidate):
        raise ValueError("Invalid release identity")
    document = json.loads(raw)
    if (
        not isinstance(document, dict)
        or set(document) != {"schema_version", "package", "evidence"}
        or type(document["schema_version"]) is not int
        or document["schema_version"] != 1
        or document["package"] != package
    ):
        raise ValueError("Invalid private release envelope")
    evidence = document["evidence"]
    if (
        not isinstance(evidence, dict)
        or evidence.get("scope") != PACKAGES[package]
        or evidence.get("commit") != commit
        or evidence.get("candidate_sha256") != candidate
    ):
        raise ValueError("Private release identity mismatch")
    return evidence


def verify_artifact(package, repo, commit, run_id):
    require_package(package)
    if package == "NBP":
        from scripts.verify_nbp_cutover import verify

        return verify(repo, commit, run_id)
    if package == "NBP_HISTORY":
        from scripts.nbp_history_release import verify

        return verify(repo, commit, run_id)
    if package == "NBP_DAILY_CORE":
        from scripts.nbp_daily_core_release import verify

        return verify(repo, commit, run_id)
    if package == "NBP_DAILY_ACTIVATION":
        from scripts.nbp_daily_activation_release import verify

        return verify(repo, commit, run_id)
    if package == "BLS_CURRENT_ACTIVATION":
        from scripts.bls_current_activation_release import verify

        return verify(repo, commit, run_id)
    if package in {"BLS", "EODHD_STAGE"}:
        from scripts.release_evidence import verify_main

        verify_main(repo, commit, run_id)
        # Private candidate is rebuilt only after owner environment approval.
        return None
    if package == "BRONZE":
        from scripts.shared_bronze_release import verify

        return verify(repo, commit, run_id)
    if package == "BLS_HISTORY":
        from scripts.bls_history_replay import verify

        return verify(repo, commit, run_id)
    if package == "SHARED_FINALIZER":
        from scripts.shared_finalizer_release import verify

        return verify(repo, commit, run_id)
    if package == "BLS_SILVER":
        from scripts.bls_silver_release import verify

        return verify(repo, commit, run_id)
    if package == "BLS_GOLD":
        from scripts.bls_gold_release import verify

        return verify(repo, commit, run_id)
    if package == "TREASURY":
        from scripts.treasury_core_release import verify

        return verify(repo, commit, run_id)
    if package == "DOL_EDGE":
        from scripts.dol_edge_release import verify

        return verify(repo, commit, run_id)
    if package == "SHARED_SCHEDULER":
        from scripts.shared_scheduler_release import verify

        return verify(repo, commit, run_id)
    if package == "BRONZE_SCOPE_V5":
        from scripts.bronze_scope_v5_release import verify

        return verify(repo, commit, run_id)
    if package == "TREASURY_EDGE":
        from scripts.treasury_edge_release import verify

        return verify(repo, commit, run_id)
    if package == "EODHD_CUTOVER":
        from scripts.eodhd_cutover_release_candidate import verify

        return verify(repo, commit, run_id)
    if package == "EODHD_QUOTA_EDGE":
        from scripts.eodhd_quota_edge_release import verify

        return verify(repo, commit, run_id)
    if package == "EODHD_DIRECT_EDGE":
        from scripts.eodhd_direct_edge_release import verify

        return verify(repo, commit, run_id)
    if package == "EODHD_DIRECT_SQL":
        from scripts.eodhd_direct_sql_release import verify

        return verify(repo, commit, run_id)
    if package == "EODHD_EDGE":
        from scripts.eodhd_edge_release import verify

        return verify(repo, commit, run_id)
    if package == "EODHD_RUNTIME_BRIDGE":
        from scripts.eodhd_runtime_bridge_release import verify

        return verify(repo, commit, run_id)
    if package == "TREASURY_BRIDGE":
        from scripts.treasury_bridge_release import verify

        return verify(repo, commit, run_id)
    if package == "TREASURY_ROUTE":
        from scripts.treasury_route_release import verify

        return verify(repo, commit, run_id)
    if package == "TREASURY_SMOKE":
        from scripts.treasury_smoke_release import verify

        return verify(repo, commit, run_id)
    if package == "TREASURY_GOLD":
        from scripts.treasury_gold_release import verify

        return verify(repo, commit, run_id)
    if package == "TREASURY_FINALIZER_V3":
        from scripts.treasury_finalizer_v3_release import verify

        return verify(repo, commit, run_id)
    if package == "TREASURY_TICK_V5_ACTIVATION":
        from scripts.treasury_tick_v5_release import verify

        return verify(repo, commit, run_id)
    if package == "TREASURY_H15":
        from scripts.treasury_h15_release import verify

        return verify(repo, commit, run_id)
    if package == "TREASURY_SILVER":
        from scripts.treasury_silver_release import verify

        return verify(repo, commit, run_id)
    if package == "TREASURY_WARSAW_ACTIVATION":
        from scripts.treasury_warsaw_release import verify

        return verify(repo, commit, run_id)
    if package == "SHARED_TICK_V3":
        from scripts.shared_tick_v3_release import verify

        return verify(repo, commit, run_id)
    if package == "DOL_GOLD":
        from scripts.dol_gold_release import verify

        return verify(repo, commit, run_id)
    if package == "DOL_HISTORY":
        from scripts.dol_history_release_inputs import verify

        return verify(repo, commit, run_id)
    if package == "DOL":
        from scripts.dol_activation_release import verify

        return verify(repo, commit, run_id)
    if package == "ETFIQ_DR04_PARSER":
        from scripts.etfiq_dr04_parser_release import verify

        return verify(repo, commit, run_id)

    if package == "P07_ARCHIVE_FAULT_ISOLATION":
        from scripts.p07_archive_fault_isolation_release import verify

        return verify(repo, commit, run_id)

    if package == "P07_BLS_P0_LINEAGE":
        from scripts.p07_bls_p0_lineage_release import verify

        return verify(repo, commit, run_id)

    if package == "P07_DISPATCH_GLOBAL_MANIFEST":
        from scripts.p07_dispatch_global_manifest_release import verify

        return verify(repo, commit, run_id)

    if package == "P07_SOURCE_LOCAL_BUSY":
        from scripts.p07_source_local_busy_release import verify

        return verify(repo, commit, run_id)

    if package == "P05_TREASURY_HOLIDAY":
        from scripts.p05_treasury_holiday_release import verify

        return verify(repo, commit, run_id)

    if package == "ETFIQ_RECOVERY_INSTALL":
        from scripts.etfiq_recovery_install import verify

        return verify(repo, commit, run_id)
    if package == "ETFIQ_RECOVERY_REHEARSAL":
        from scripts.etfiq_recovery_rehearsal import verify

        return verify(repo, commit, run_id)
    if package == "ETFIQ_STAGE":
        from scripts.etfiq_stage_release import verify

        return verify(repo, commit, run_id)
    if package in {"ETFIQ_ACTIVATION", "ETFIQ_STOP", "ETFIQ_TEST_TRANSFER", "ETFIQ_TEST_RESTORE"}:
        from scripts.etfiq_activation_release import verify

        return verify(repo, commit, run_id)
    if package == "SEC_STAGE":
        from scripts.sec_stage_release import verify

        return verify(repo, commit, run_id)
    if package == "SEC_RUNTIME_STAGE":
        from scripts.sec_runtime_stage_release import verify

        return verify(repo, commit, run_id)
    raise ValueError("No qualified package verifier")


def execute_package(package):
    require_package(package)
    if package == "NBP":
        from scripts.deploy_nbp_cutover import main

        return main()
    if package == "NBP_HISTORY":
        from scripts.deploy_nbp_history import main

        return main()
    if package == "NBP_DAILY_CORE":
        from scripts.deploy_nbp_daily_core import main

        return main()
    if package == "NBP_DAILY_ACTIVATION":
        from scripts.deploy_nbp_daily_activation import main

        return main()
    if package == "BLS_CURRENT_ACTIVATION":
        from scripts.deploy_bls_current_activation import main

        return main()
    if package == "BLS":
        from scripts.deploy_bls_cutover import main

        return main()
    if package == "BRONZE":
        from scripts.deploy_shared_bronze import main

        return main()
    if package == "BLS_HISTORY":
        from scripts.deploy_bls_history import main

        return main()
    if package == "SHARED_FINALIZER":
        from scripts.deploy_shared_finalizer import main

        return main()
    if package == "BLS_SILVER":
        from scripts.deploy_bls_silver import main

        return main()
    if package == "BLS_GOLD":
        from scripts.deploy_bls_gold import main

        return main()
    if package == "TREASURY":
        from scripts.deploy_treasury_core import main

        return main()
    if package == "DOL_EDGE":
        from scripts.deploy_dol_edge import main

        return main()
    if package == "SHARED_SCHEDULER":
        from scripts.deploy_shared_scheduler import main

        return main()
    if package == "BRONZE_SCOPE_V5":
        from scripts.deploy_bronze_scope_v5 import main

        return main()
    if package == "TREASURY_EDGE":
        from scripts.deploy_treasury_edge import main

        return main()
    if package == "EODHD_CUTOVER":
        from scripts.deploy_eodhd_cutover import main

        return main()
    if package == "EODHD_QUOTA_EDGE":
        from scripts.deploy_eodhd_quota_edge import main

        return main()
    if package == "EODHD_DIRECT_EDGE":
        from scripts.deploy_eodhd_direct_edge import main

        return main()
    if package == "EODHD_DIRECT_SQL":
        from scripts.deploy_eodhd_direct_sql import main

        return main()
    if package == "EODHD_EDGE":
        from scripts.deploy_eodhd_edge import main

        return main()
    if package == "EODHD_RUNTIME_BRIDGE":
        from scripts.deploy_eodhd_runtime_bridge import main

        return main()
    if package == "TREASURY_BRIDGE":
        from scripts.deploy_treasury_bridge import main

        return main()
    if package == "TREASURY_ROUTE":
        from scripts.deploy_treasury_route import main

        return main()
    if package == "TREASURY_SMOKE":
        from scripts.deploy_treasury_smoke import main

        return main()
    if package == "TREASURY_GOLD":
        from scripts.deploy_treasury_gold import main

        return main()
    if package == "TREASURY_FINALIZER_V3":
        from scripts.deploy_treasury_finalizer_v3 import main

        return main()
    if package == "TREASURY_TICK_V5_ACTIVATION":
        from scripts.deploy_treasury_tick_v5 import main

        return main()
    if package == "TREASURY_H15":
        from scripts.deploy_treasury_h15 import main

        return main()
    if package == "TREASURY_SILVER":
        from scripts.deploy_treasury_silver import main

        return main()
    if package == "TREASURY_WARSAW_ACTIVATION":
        from scripts.deploy_treasury_warsaw import main

        return main()
    if package == "SHARED_TICK_V3":
        from scripts.deploy_shared_tick_v3 import main

        return main()
    if package == "DOL_GOLD":
        from scripts.deploy_dol_gold import main

        return main()
    if package == "DOL_HISTORY":
        from scripts.deploy_dol_history import main

        return main()
    if package == "DOL":
        from scripts.deploy_dol_activation import main

        return main()
    if package == "ETFIQ_DR04_PARSER":
        from scripts.deploy_etfiq_dr04_parser import main

        return main()

    if package == "P07_ARCHIVE_FAULT_ISOLATION":
        from scripts.deploy_p07_archive_fault_isolation import main

        return main()

    if package == "P07_BLS_P0_LINEAGE":
        from scripts.deploy_p07_bls_p0_lineage import main

        return main()

    if package == "P07_DISPATCH_GLOBAL_MANIFEST":
        from scripts.deploy_p07_dispatch_global_manifest import main

        return main()

    if package == "P07_SOURCE_LOCAL_BUSY":
        from scripts.deploy_p07_source_local_busy import main

        return main()

    if package == "P05_TREASURY_HOLIDAY":
        from scripts.deploy_p05_treasury_holiday import main

        return main()

    if package == "ETFIQ_RECOVERY_INSTALL":
        from scripts.deploy_etfiq_recovery_install import main

        return main()
    if package == "ETFIQ_RECOVERY_REHEARSAL":
        from scripts.deploy_etfiq_recovery_rehearsal import main

        return main()
    if package == "ETFIQ_STAGE":
        from scripts.deploy_etfiq_stage import main

        return main()
    if package in {"ETFIQ_ACTIVATION", "ETFIQ_STOP", "ETFIQ_TEST_TRANSFER", "ETFIQ_TEST_RESTORE"}:
        from scripts.deploy_etfiq_activation import main

        return main()
    if package == "SEC_STAGE":
        from scripts.deploy_sec_stage import main

        return main()
    if package == "SEC_RUNTIME_STAGE":
        from scripts.deploy_sec_runtime_stage import main

        return main()
    if package == "EODHD_STAGE":
        from scripts.deploy_eodhd_stage import main

        return main()
    raise ValueError("No qualified package executor")
