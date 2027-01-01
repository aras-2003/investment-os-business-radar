"""Execute exact registered Bronze schema in an isolated disposable database."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from scripts.check_bronze_schema import (
    CONTROL_ETFIQ_PROFILE,
    ETFIQ_TERMINAL_GUARD_PROFILE,
    EXPECTED_BY_PROFILE,
    schema_paths,
    schema_profile_valid,
)
from scripts.check_control_claim import SHA256, claim_paths, claim_profile_valid
from scripts.check_control_runtime import PROFILES, runtime_paths, runtime_profile_valid
from scripts.eodhd_direct_profiles import DIRECT_PROFILES
from scripts.eodhd_dispatch_profiles import DISPATCH_PROFILES
from scripts.etfiq_deadline_profiles import DEADLINE_PROFILES
from scripts.run_control_claim import concurrent_claim
from scripts.run_control_direct_pair import run as run_nbp_pair
from scripts.run_eodhd_claim import run as run_eodhd_claim
from scripts.run_eodhd_direct_receipt import run as run_eodhd_direct_receipt
from scripts.run_eodhd_dispatch import run as run_eodhd_dispatch
from scripts.run_eodhd_finalizer import run as run_eodhd_finalizer
from scripts.run_eodhd_finalizer import run_prepare as run_eodhd_prepare
from scripts.run_eodhd_finalizer import run_publish as run_eodhd_publish
from scripts.run_etfiq_atomic_writer import run as run_etfiq_atomic_writer
from scripts.run_etfiq_attempt_contention import run as run_etfiq_attempt_contention
from scripts.run_etfiq_batch_finalizer import run as run_etfiq_batch_finalizer
from scripts.run_etfiq_batch_route import registered_attempt_split
from scripts.run_etfiq_batch_route import run as run_etfiq_batch_route
from scripts.run_etfiq_failure_finalizer import run as run_etfiq_failure_finalizer
from scripts.run_etfiq_page_finalizer import run as run_etfiq_page_finalizer
from scripts.run_etfiq_page_receipt import run as run_etfiq_page_receipt
from scripts.run_etfiq_prepare_response import run as run_etfiq_prepare_response
from scripts.run_etfiq_receipt_verifier import run as run_etfiq_receipt_verifier
from scripts.run_etfiq_reservation import run as run_etfiq_reservation
from scripts.run_etfiq_trusted_capture import run as run_etfiq_trusted_capture

ROOT = Path(__file__).resolve().parents[1]


def run_dol_gold(container, raw, contract):
    """Run the exact pinned SQL and fixture in a separate disposable database."""
    fixture = (ROOT / contract["test"]).read_bytes()
    marker = b"-- DOL_GOLD_ARTIFACT_INSERTION_POINT"
    if hashlib.sha256(fixture).hexdigest() != contract["test_sha256"] or fixture.count(marker) != 1:
        raise ValueError("Unverified DOL Gold fixture")
    db = "dol_gold_admission"
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", db], check=True)
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db]
    rollback_check = (
        b"\nDO $$ BEGIN IF to_regnamespace('investment_os_internal') IS NOT NULL "
        b"THEN RAISE EXCEPTION 'DOL Gold rollback residue'; END IF; END $$;\n"
    )
    subprocess.run(cmd, input=fixture.replace(marker, raw) + rollback_check, check=True, timeout=30)
    print("PASS: exact DOL Gold function, revision cutoff, lineage, ACL and rollback")


def run_eodhd_route(container, raw, contract):
    """Test exact current-route SQL against isolated synthetic authority only."""
    fixture = (ROOT / contract["dependency_fixture"]).read_bytes()
    test = (ROOT / contract["test"]).read_bytes()
    if (
        hashlib.sha256(fixture).hexdigest() != contract["dependency_fixture_sha256"]
        or hashlib.sha256(test).hexdigest() != contract["test_sha256"]
    ):
        raise ValueError("Unverified EODHD route fixture")
    db = "p01_eodhd_route_admission"
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", db], check=True)
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db, "--single-transaction"]
    subprocess.run(cmd, input=fixture + raw + test, check=True, timeout=30)
    print("PASS: EODHD exact route, authority rejection and ACL (synthetic only)")


def run_eodhd_verify(container, raw, contract):
    """Test exact current-vintage verifier with isolated synthetic private dependencies."""
    fixture = (ROOT / contract["dependency_fixture"]).read_bytes()
    test = (ROOT / contract["test"]).read_bytes()
    if (
        hashlib.sha256(fixture).hexdigest() != contract["dependency_fixture_sha256"]
        or hashlib.sha256(test).hexdigest() != contract["test_sha256"]
    ):
        raise ValueError("Unverified EODHD verifier fixture")
    db = "p01_eodhd_verify_admission"
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", db], check=True)
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db, "--single-transaction"]
    subprocess.run(cmd, input=fixture + raw + test, check=True, timeout=30)
    print(
        "PASS: EODHD exact Silver verifier, written/no-change, fail-closed PIT and ACL (synthetic)"
    )


def run(container):
    ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
    schemas = schema_paths(ledger)
    if not schemas:
        return
    profiles = {row["test_profile"] for row in schemas.values()}
    if (CONTROL_ETFIQ_PROFILE in profiles) != (ETFIQ_TERMINAL_GUARD_PROFILE in profiles):
        raise ValueError("ETFIQ execution schema and terminal guard must be qualified together")
    db = "bronze_schema_admission"
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", db], check=True)
    cmd = [
        "docker",
        "exec",
        "-i",
        container,
        "psql",
        "-X",
        "-v",
        "ON_ERROR_STOP=1",
        "--single-transaction",
        "-U",
        "postgres",
        "-d",
        db,
    ]
    subprocess.run(cmd, input=b"CREATE SCHEMA investment_os_internal;", check=True)
    for path, contract in schemas.items():
        entry = next(row for row in ledger["migrations"] if row["path"] == path)
        raw = (ROOT / path).read_bytes()
        if (
            hashlib.sha256(raw).hexdigest() != entry["sha256"]
            or raw.decode() != EXPECTED_BY_PROFILE[contract["test_profile"]]
            or not schema_profile_valid(contract)
        ):
            raise ValueError("Unverified Bronze schema bytes")
        subprocess.run(cmd, input=raw, check=True)
        subprocess.run(cmd, input=(ROOT / contract["test"]).read_bytes(), check=True)
        print("PASS: exact registered Bronze schema, constraints and target ACL rehearsal")
    for path, contract in claim_paths(ledger).items():
        entry = next(row for row in ledger["migrations"] if row["path"] == path)
        raw = (ROOT / path).read_bytes()
        if (
            hashlib.sha256(raw).hexdigest() != entry["sha256"]
            or entry["sha256"] != SHA256
            or not claim_profile_valid(contract)
        ):
            raise ValueError("Unverified control claim bytes")
        subprocess.run(cmd, input=raw, check=True, timeout=30)
        subprocess.run(cmd, input=(ROOT / contract["test"]).read_bytes(), check=True, timeout=30)
        concurrent_claim(cmd)
    runtimes = runtime_paths(ledger)
    if runtimes:
        eodhd_publish_profiles = {
            "bounded_eodhd_result_schema_v1",
            "bounded_eodhd_publish_event_v1",
        }
        eodhd_publish_seen = {c["test_profile"] for c in runtimes.values()} & eodhd_publish_profiles
        if eodhd_publish_seen and eodhd_publish_seen != eodhd_publish_profiles:
            raise ValueError("EODHD result and publisher must be qualified together")
        for entry in ledger["migrations"]:
            if entry["id"] in {"BR-C-SHARED-01", "BR-B-TREASURY-01"}:
                raw = (ROOT / entry["path"]).read_bytes()
                if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
                    raise ValueError("Unverified runtime dependency")
                subprocess.run(cmd, input=raw, check=True, timeout=30)
        pair_profiles = {"bounded_control_nbp_dispatch_v1", "bounded_control_nbp_response_v1"}
        pair_seen = set()
        bls_transport_profiles = {
            "bounded_bls_scope_v1",
            "bounded_bls_dispatch_v1",
            "bounded_bls_response_v1",
            "bounded_bls_plan_current_v1",
            "bounded_bls_capture_clock_v2",
            "bounded_bls_receipt_bind_v1",
            "bounded_bls_publish_v1",
            "bounded_bls_failure_bind_v1",
            "bounded_bls_finish_v1",
            "bounded_control_tick_v4",
        }
        bls_transport_seen = set()
        lifecycle_profiles = {
            "bounded_nbp_receipt_bind_v1",
            "bounded_nbp_failure_bind_v1",
            "bounded_nbp_pair_finalize_v1",
            "bounded_nbp_pair_finish_v1",
            "bounded_nbp_receipt_route_v1",
            "bounded_control_tick_v2",
            "bounded_control_tick_v3",
        }
        lifecycle_seen = set()
        treasury_warsaw_profiles = {
            "bounded_treasury_warsaw_plan_v1",
            "bounded_control_dispatch_v2",
        }
        treasury_warsaw_seen = set()
        treasury_silver_profiles = {
            "bounded_treasury_silver_facts_v1",
            "bounded_treasury_silver_spreads_v1",
            "bounded_treasury_silver_binding_v1",
            "bounded_treasury_h15_reconcile_v1",
            "bounded_treasury_gold_context_v1",
            "bounded_treasury_report_context_v1",
        }
        treasury_silver_seen = set()
        etfiq_capture_profiles = {
            "bounded_etfiq_store_computed_v1",
            "bounded_etfiq_read_computed_v1",
        }
        etfiq_capture_seen = set()
        etfiq_writer_seen = False
        etfiq_page_receipt_seen = False
        etfiq_event_bind_seen = False
        etfiq_read_proof_profiles = {
            "bounded_etfiq_batch_scope_v1",
            "bounded_etfiq_page_transport_proof_v1",
        }
        etfiq_read_proof_seen = set()
        etfiq_settlement_profiles = {
            "bounded_etfiq_batch_receipts_v1",
            "bounded_etfiq_failure_scope_v1",
        }
        etfiq_settlement_seen = set()
        etfiq_projection_profiles = {
            "bounded_etfiq_batch_audit_v1",
            "bounded_etfiq_monitor_evidence_v1",
        }
        etfiq_projection_seen = set()
        etfiq_failure_bind_seen = False
        etfiq_failure_attempt_seen = False
        etfiq_batch_finalizer_seen = False
        for path, contract in runtimes.items():
            entry = next(row for row in ledger["migrations"] if row["path"] == path)
            raw = (ROOT / path).read_bytes()
            if (
                not runtime_profile_valid(contract)
                or hashlib.sha256(raw).hexdigest() != entry["sha256"]
                or entry["sha256"] != PROFILES[contract["test_profile"]]["sha256"]
            ):
                raise ValueError("Unverified runtime artifact")
            if contract["test_profile"] in DIRECT_PROFILES:
                if contract["test_profile"] == "bounded_eodhd_direct_submit_v1":
                    run_eodhd_direct_receipt(container, ledger)
                continue
            if contract["test_profile"] in DISPATCH_PROFILES:
                if contract["test_profile"] == "bounded_control_tick_v6":
                    run_eodhd_dispatch(container, ledger)
                continue
            if contract["test_profile"] in DEADLINE_PROFILES:
                # The mandatory deadline admission runner executes the complete
                # six-artifact closure in a separate disposable database.
                continue
            if contract["test_profile"] in {
                "bounded_etfiq_diagnostic_store_v2",
                "bounded_etfiq_diagnostic_read_v2",
                "bounded_etfiq_diagnostic_capture_v2",
                "bounded_etfiq_diagnostic_bind_v2",
            }:
                # The registered v4 composition runs all four exact diagnostic successors.
                continue
            if contract["test_profile"] == "bounded_etfiq_family_prepare_v3":
                # The registered v4 suite also exercises the historical v3 route.
                continue
            if contract["test_profile"] == "bounded_etfiq_vintage_prepare_v5":
                # The v4 suite runs both exact versions and all diagnostics.
                continue
            if contract["test_profile"] == "bounded_etfiq_vintage_prepare_v4":
                run_etfiq_batch_route(
                    cmd,
                    ledger,
                    PROFILES["bounded_etfiq_batch_route_v1"],
                    PROFILES["bounded_etfiq_batch_finalizer_v2"],
                    family_only=True,
                )
                continue
            if contract["test_profile"] == "bounded_etfiq_batch_finalizer_v2":
                run_etfiq_batch_route(
                    cmd, ledger, PROFILES["bounded_etfiq_batch_route_v1"], contract
                )
                continue
            if contract["test_profile"] == "bounded_etfiq_batch_route_v1":
                run_etfiq_batch_route(cmd, ledger, PROFILES["bounded_etfiq_batch_route_v1"])
                continue
            if contract["test_profile"] == "bounded_etfiq_failure_finalizer_v1":
                run_etfiq_failure_finalizer(
                    cmd, ledger, PROFILES["bounded_etfiq_failure_finalizer_v1"]
                )
                continue
            if contract["test_profile"] == "bounded_etfiq_page_finalizer_v1":
                run_etfiq_page_finalizer(cmd, ledger, PROFILES["bounded_etfiq_page_finalizer_v1"])
                continue
            if contract["test_profile"] == "bounded_etfiq_trusted_capture_v1":
                run_etfiq_trusted_capture(cmd, ledger, PROFILES["bounded_etfiq_trusted_capture_v1"])
                continue
            if contract["test_profile"] == "bounded_etfiq_reservation_v1":
                run_etfiq_reservation(cmd, ledger, PROFILES["bounded_etfiq_reservation_v1"])
                continue
            if contract["test_profile"] == "bounded_etfiq_prepare_response_v1":
                run_etfiq_prepare_response(
                    cmd, ledger, PROFILES["bounded_etfiq_prepare_response_v1"]
                )
                continue
            if contract["test_profile"] == "bounded_etfiq_atomic_writer_v1":
                etfiq_writer_seen = True
                continue
            if contract["test_profile"] == "bounded_etfiq_page_receipt_v1":
                etfiq_page_receipt_seen = True
                continue
            if contract["test_profile"] == "bounded_etfiq_bind_event_v1":
                etfiq_event_bind_seen = True
                continue
            if contract["test_profile"] == "bounded_etfiq_verify_receipts_v1":
                run_etfiq_receipt_verifier(cmd, ledger, raw, contract)
                continue
            if contract["test_profile"] == "bounded_etfiq_batch_finalizer_v1":
                etfiq_batch_finalizer_seen = True
                continue
            if contract["test_profile"] in {
                "bounded_etfiq_attempt_due_guard_v1",
                "bounded_etfiq_failure_attempt_v2",
            }:
                # Run the exact registered pair together below, after the historical v1.
                continue
            if contract["test_profile"] == "bounded_etfiq_failure_attempt_v1":
                etfiq_failure_attempt_seen = True
                continue
            if contract["test_profile"] == "bounded_etfiq_failure_bind_v1":
                etfiq_failure_bind_seen = True
                continue
            if contract["test_profile"] in eodhd_publish_profiles:
                if contract["test_profile"] == "bounded_eodhd_publish_event_v1":
                    run_eodhd_publish(container, ledger, PROFILES)
                continue
            if contract["test_profile"] == "bounded_eodhd_prepare_event_v1":
                run_eodhd_prepare(
                    container,
                    ledger,
                    raw,
                    contract,
                    PROFILES["bounded_eodhd_approved_route_v1"],
                    PROFILES["bounded_eodhd_claim_reserve_v1"],
                    PROFILES["bounded_eodhd_finalizer_v1"],
                )
                continue
            if contract["test_profile"] == "bounded_eodhd_verify_current_v1":
                run_eodhd_verify(container, raw, contract)
                continue
            if contract["test_profile"] == "bounded_eodhd_finalizer_v1":
                run_eodhd_finalizer(
                    container,
                    ledger,
                    raw,
                    contract,
                    PROFILES["bounded_eodhd_approved_route_v1"],
                    PROFILES["bounded_eodhd_claim_reserve_v1"],
                )
                continue
            if contract["test_profile"] == "bounded_eodhd_claim_reserve_v1":
                run_eodhd_claim(
                    container, ledger, raw, contract, PROFILES["bounded_eodhd_approved_route_v1"]
                )
                continue
            if contract["test_profile"] == "bounded_eodhd_approved_route_v1":
                run_eodhd_route(container, raw, contract)
                continue
            if contract["test_profile"] == "bounded_dol_gold_history_context_v1":
                run_dol_gold(container, raw, contract)
                continue
            if contract["test_profile"] in etfiq_projection_profiles:
                etfiq_projection_seen.add(contract["test_profile"])
                continue
            if contract["test_profile"] == "bounded_control_tick_v5":
                # The exact registered bytes run in the isolated Treasury core
                # candidate and NBP/BLS regressions in this same CI job.
                continue
            if contract["test_profile"] in etfiq_settlement_profiles:
                etfiq_settlement_seen.add(contract["test_profile"])
                continue
            if contract["test_profile"] in etfiq_read_proof_profiles:
                etfiq_read_proof_seen.add(contract["test_profile"])
                continue
            if contract["test_profile"] in etfiq_capture_profiles:
                etfiq_capture_seen.add(contract["test_profile"])
                continue
            if contract["test_profile"] in treasury_silver_profiles:
                treasury_silver_seen.add(contract["test_profile"])
                # Run all three on the completed synthetic Treasury smoke in the core runner.
                continue
            if contract["test_profile"] in treasury_warsaw_profiles:
                treasury_warsaw_seen.add(contract["test_profile"])
                fixture = (ROOT / contract["dependency_fixture"]).read_bytes()
                if hashlib.sha256(fixture).hexdigest() != contract["dependency_fixture_sha256"]:
                    raise ValueError("Unverified Treasury Warsaw dependency fixture")
                # Exact artifacts run together after the Treasury smoke in its isolated runner.
                continue
            if contract["test_profile"] in bls_transport_profiles:
                bls_transport_seen.add(contract["test_profile"])
                # Exact artifacts are exercised by the isolated BLS transport runner.
                continue
            if contract["test_profile"] in lifecycle_profiles:
                lifecycle_seen.add(contract["test_profile"])
                if "dependency_fixture" in contract:
                    fixture = (ROOT / contract["dependency_fixture"]).read_bytes()
                    if hashlib.sha256(fixture).hexdigest() != contract["dependency_fixture_sha256"]:
                        raise ValueError("Unverified lifecycle dependency fixture")
                # The exact registered artifacts execute together in the lifecycle runner.
                continue
            if contract["test_profile"] in pair_profiles:
                pair_seen.add(contract["test_profile"])
                if "dependency_fixture" in contract:
                    fixture = (ROOT / contract["dependency_fixture"]).read_bytes()
                    if hashlib.sha256(fixture).hexdigest() != contract["dependency_fixture_sha256"]:
                        raise ValueError("Unverified pair dependency fixture")
                continue
            if "dependency_fixture" in contract:
                fixture = (ROOT / contract["dependency_fixture"]).read_bytes()
                if hashlib.sha256(fixture).hexdigest() != contract["dependency_fixture_sha256"]:
                    raise ValueError("Unverified runtime dependency fixture")
                subprocess.run(cmd, input=fixture, check=True, timeout=30)
            subprocess.run(cmd, input=raw, check=True, timeout=30)
            subprocess.run(
                cmd, input=(ROOT / contract["test"]).read_bytes(), check=True, timeout=30
            )
        if etfiq_capture_seen:
            if etfiq_capture_seen != etfiq_capture_profiles:
                raise ValueError("Incomplete ETFIQ capture runtime profiles")
            # The exact already admitted pure dependency is required by both functions.
            dependency = next(row for row in ledger["migrations"] if row["id"] == "BR-B-ETFIQ-02")
            expected_path = "business-radar/bronze/etfiq/computed_capture_v1.sql"
            expected_sha = "f450221d55f3660cecbf1199cea6d362b06d5bbeaf9b7fe1e878be9a84caefe6"
            raw = (ROOT / expected_path).read_bytes()
            if (
                dependency["path"] != expected_path
                or dependency["status"] != "TEST_ONLY"
                or dependency["sha256"] != expected_sha
                or hashlib.sha256(raw).hexdigest() != expected_sha
            ):
                raise ValueError("Unverified ETFIQ computed envelope dependency")
            subprocess.run(cmd, input=raw, check=True, timeout=30)
            for profile in sorted(etfiq_capture_profiles, reverse=True):
                path = PROFILES[profile]["source"]
                subprocess.run(cmd, input=(ROOT / path).read_bytes(), check=True, timeout=30)
            fixture = ROOT / PROFILES["bounded_etfiq_store_computed_v1"]["test"]
            subprocess.run(cmd, input=fixture.read_bytes(), check=True, timeout=30)
            print("PASS: exact ETFIQ computed capture store/read, replay and rollback")
        if etfiq_event_bind_seen:
            if (
                etfiq_capture_seen != etfiq_capture_profiles
                or ETFIQ_TERMINAL_GUARD_PROFILE not in profiles
            ):
                raise ValueError("Incomplete ETFIQ event binder dependencies")
            # Both transforms are already admitted pure functions. The computed
            # envelope and reader were installed by the capture group above.
            for migration_id, expected_path, expected_sha in (
                (
                    "BR-S-ETFIQ-01",
                    "business-radar/silver/etfiq/project_v1.sql",
                    "ee882c8c7f1822e7f0903afdbaadf82211545f5a3c50b7b5378a92862accf8ab",
                ),
                (
                    "BR-S-ETFIQ-02",
                    "business-radar/silver/etfiq/bind_capture_v1.sql",
                    "4c34743e6dad9378eae5c698617b41cab8e1a02028362eb5d63d4b24584c175b",
                ),
            ):
                entry = next(row for row in ledger["migrations"] if row["id"] == migration_id)
                raw = (ROOT / expected_path).read_bytes()
                if (
                    entry["path"] != expected_path
                    or entry["status"] != "TEST_ONLY"
                    or entry["sha256"] != expected_sha
                    or hashlib.sha256(raw).hexdigest() != expected_sha
                ):
                    raise ValueError("Unverified ETFIQ event binder pure dependency")
                subprocess.run(cmd, input=raw, check=True, timeout=30)
            proof = PROFILES["bounded_etfiq_bind_event_v1"]
            source = (ROOT / proof["source"]).read_bytes()
            fixture = (ROOT / proof["test"]).read_bytes()
            if (
                hashlib.sha256(source).hexdigest() != proof["sha256"]
                or hashlib.sha256(fixture).hexdigest() != proof["test_sha256"]
            ):
                raise ValueError("Unverified ETFIQ event binder source or fixture")
            subprocess.run(cmd, input=source, check=True, timeout=30)
            subprocess.run(cmd, input=fixture, check=True, timeout=30)
            print("PASS: ETFIQ exact event binding, family/vintage selection and terminal PIT")
        if etfiq_page_receipt_seen:
            if not etfiq_event_bind_seen:
                raise ValueError("Missing admitted ETFIQ event binder")
            run_etfiq_page_receipt(cmd, ledger, PROFILES["bounded_etfiq_page_receipt_v1"])
        if etfiq_writer_seen:
            if not (etfiq_event_bind_seen and etfiq_page_receipt_seen):
                raise ValueError("Missing admitted ETFIQ writer dependencies")
            run_etfiq_atomic_writer(cmd, ledger, PROFILES["bounded_etfiq_atomic_writer_v1"])
        if etfiq_read_proof_seen:
            if etfiq_read_proof_seen != etfiq_read_proof_profiles:
                raise ValueError("Incomplete ETFIQ read proof profiles")
            proof = PROFILES["bounded_etfiq_batch_scope_v1"]
            for field in ("dependency_fixture", "test"):
                raw = (ROOT / proof[field]).read_bytes()
                if hashlib.sha256(raw).hexdigest() != proof[field + "_sha256"]:
                    raise ValueError("Unverified ETFIQ read proof fixture")
                if field == "dependency_fixture":
                    subprocess.run(cmd, input=raw, check=True, timeout=30)
            for profile in sorted(etfiq_read_proof_profiles):
                path = PROFILES[profile]["source"]
                subprocess.run(cmd, input=(ROOT / path).read_bytes(), check=True, timeout=30)
            subprocess.run(cmd, input=(ROOT / proof["test"]).read_bytes(), check=True, timeout=30)
            print("PASS: ETFIQ exact batch scope and explicit as-of transport receipt proof")
        if etfiq_settlement_seen:
            if (
                etfiq_settlement_seen != etfiq_settlement_profiles
                or etfiq_read_proof_seen != etfiq_read_proof_profiles
            ):
                raise ValueError("Incomplete ETFIQ settlement dependency profiles")
            proof = PROFILES["bounded_etfiq_batch_receipts_v1"]
            for field in ("dependency_fixture", "test"):
                raw = (ROOT / proof[field]).read_bytes()
                if hashlib.sha256(raw).hexdigest() != proof[field + "_sha256"]:
                    raise ValueError("Unverified ETFIQ settlement fixture")
                if field == "dependency_fixture":
                    subprocess.run(cmd, input=raw, check=True, timeout=30)
            for profile in sorted(etfiq_settlement_profiles):
                path = PROFILES[profile]["source"]
                subprocess.run(cmd, input=(ROOT / path).read_bytes(), check=True, timeout=30)
            subprocess.run(cmd, input=(ROOT / proof["test"]).read_bytes(), check=True, timeout=30)
            print("PASS: ETFIQ exact settlement receipt set and failure vintage scope")
        if etfiq_projection_seen:
            if (
                etfiq_projection_seen != etfiq_projection_profiles
                or etfiq_settlement_seen != etfiq_settlement_profiles
                or etfiq_read_proof_seen != etfiq_read_proof_profiles
            ):
                raise ValueError("Incomplete ETFIQ read projection dependency profiles")
            proof = PROFILES["bounded_etfiq_batch_audit_v1"]
            for field in ("dependency_fixture", "test"):
                raw = (ROOT / proof[field]).read_bytes()
                if hashlib.sha256(raw).hexdigest() != proof[field + "_sha256"]:
                    raise ValueError("Unverified ETFIQ read projection fixture")
                if field == "dependency_fixture":
                    subprocess.run(cmd, input=raw, check=True, timeout=30)
            for profile in sorted(etfiq_projection_profiles):
                path = PROFILES[profile]["source"]
                subprocess.run(cmd, input=(ROOT / path).read_bytes(), check=True, timeout=30)
            subprocess.run(cmd, input=(ROOT / proof["test"]).read_bytes(), check=True, timeout=30)
            print("PASS: ETFIQ exact read projection, receipt identity and cutoff regression")
        if etfiq_failure_bind_seen:
            if (
                etfiq_settlement_seen != etfiq_settlement_profiles
                or etfiq_read_proof_seen != etfiq_read_proof_profiles
            ):
                raise ValueError("Incomplete ETFIQ failure binder dependencies")
            proof = PROFILES["bounded_etfiq_failure_bind_v1"]
            for field in ("dependency_fixture", "test"):
                raw = (ROOT / proof[field]).read_bytes()
                if hashlib.sha256(raw).hexdigest() != proof[field + "_sha256"]:
                    raise ValueError("Unverified ETFIQ failure binder fixture")
                if field == "dependency_fixture":
                    subprocess.run(cmd, input=raw, check=True, timeout=30)
            subprocess.run(cmd, input=(ROOT / proof["source"]).read_bytes(), check=True, timeout=30)
            subprocess.run(cmd, input=(ROOT / proof["test"]).read_bytes(), check=True, timeout=30)
            print("PASS: ETFIQ exact terminal failure binding, scope and receipt proof")
        if etfiq_failure_attempt_seen:
            if not etfiq_failure_bind_seen:
                raise ValueError("Missing admitted ETFIQ terminal failure binder")
            proof = PROFILES["bounded_etfiq_failure_attempt_v1"]
            chunks = [b"SAVEPOINT etfiq_attempt_fixture;"]
            slot_profile = PROFILES["bounded_treasury_warsaw_plan_v1"]
            slot = (ROOT / slot_profile["dependency_fixture"]).read_bytes()
            if hashlib.sha256(slot).hexdigest() != slot_profile["dependency_fixture_sha256"]:
                raise ValueError("Unverified synthetic Warsaw slot dependency")
            chunks.append(slot)
            for field in ("dependency_fixture", "source", "test"):
                raw = (ROOT / proof[field]).read_bytes()
                digest = proof["sha256" if field == "source" else field + "_sha256"]
                if hashlib.sha256(raw).hexdigest() != digest:
                    raise ValueError("Unverified ETFIQ failure attempt artifact")
                chunks.append(raw)
            chunks.append(
                b"ROLLBACK TO SAVEPOINT etfiq_attempt_fixture; "
                b"RELEASE SAVEPOINT etfiq_attempt_fixture;"
            )
            subprocess.run(cmd, input=b"\n".join(chunks), check=True, timeout=30)
            print("PASS: ETFIQ exact failure attempt, synthetic slot/queue, replay and rollback")
            guard, split = registered_attempt_split(ledger)
            guard_parity = (ROOT / "tests/fixtures/p02_attempt_due_guard_parity.sql").read_bytes()
            if (
                hashlib.sha256(guard_parity).hexdigest()
                != "a219f0489f812bc9f43bfc42e8384eb50ff312ce28423afa8da2a83a724c38d5"
            ):
                raise ValueError("Unverified ETFIQ due guard parity")
            split_chunks = [*chunks[:-2], guard, split, chunks[-2], guard_parity, chunks[-1]]
            split_chunks.append(
                b"DO $guard_rollback$ BEGIN IF to_regprocedure("
                b"'investment_os_internal.br_etfiq_attempt_due_guard_v1("
                b"bigint,timestamptz,timestamptz,timestamptz)') IS NOT NULL "
                b"THEN RAISE EXCEPTION 'P02_GUARD_ROLLBACK'; END IF; END $guard_rollback$;"
            )
            subprocess.run(cmd, input=b"\n".join(split_chunks), check=True, timeout=30)
            print("PASS: ETFIQ split attempt parity, both queue cuts, conflicts, ACL and rollback")
            run_etfiq_attempt_contention(container, cmd, chunks, guard, split)
        if etfiq_batch_finalizer_seen:
            if (
                not etfiq_failure_attempt_seen
                or not etfiq_failure_bind_seen
                or etfiq_read_proof_seen != etfiq_read_proof_profiles
                or etfiq_settlement_seen != etfiq_settlement_profiles
                or etfiq_projection_seen != etfiq_projection_profiles
            ):
                raise ValueError("Incomplete ETFIQ batch settlement dependencies")
            run_etfiq_batch_finalizer(cmd, ledger, PROFILES["bounded_etfiq_batch_finalizer_v1"])
        if treasury_silver_seen and treasury_silver_seen != treasury_silver_profiles:
            raise ValueError("Incomplete Treasury Silver runtime profiles")
        if treasury_warsaw_seen and treasury_warsaw_seen != treasury_warsaw_profiles:
            raise ValueError("Incomplete Treasury Warsaw runtime profiles")
        if bls_transport_seen and bls_transport_seen != bls_transport_profiles:
            raise ValueError("Incomplete BLS transport profiles")
        if lifecycle_seen and lifecycle_seen != lifecycle_profiles:
            raise ValueError("Incomplete registered NBP lifecycle profiles")
        if pair_seen:
            if pair_seen != pair_profiles:
                raise ValueError("Incomplete registered NBP pair profiles")
            # Exact registered SQL is exercised with a separate bounded transport double.
            run_nbp_pair(container)
        print("PASS: registered Bronze capture and shared atomic dispatcher")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    run(parser.parse_args().container)
