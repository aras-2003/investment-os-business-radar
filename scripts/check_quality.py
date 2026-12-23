"""Validate declared requirements; refuse unreconciled production source/release."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

if __package__:
    from scripts.check_bls_gold import PATH as gold_path
    from scripts.check_bls_gold import validate_identity as validate_gold
    from scripts.check_bls_silver import PATH as silver_path
    from scripts.check_bls_silver import validate_identity as validate_silver
    from scripts.check_bronze_schema import schema_paths
    from scripts.check_eodhd_codec import ARTIFACTS as EODHD_CODEC
    from scripts.check_eodhd_codec import validate_codec
    from scripts.process_profiles import procedural_paths
    from scripts.repository_layout import LAYOUT_DOCS, validate_layout
else:
    from check_bls_gold import PATH as gold_path
    from check_bls_gold import validate_identity as validate_gold
    from check_bls_silver import PATH as silver_path
    from check_bls_silver import validate_identity as validate_silver
    from check_bronze_schema import schema_paths
    from check_eodhd_codec import ARTIFACTS as EODHD_CODEC
    from check_eodhd_codec import validate_codec
    from process_profiles import procedural_paths
    from repository_layout import LAYOUT_DOCS, validate_layout

ROOT = Path(__file__).resolve().parents[1]
AR_IDS = {f"AR{i:02d}" for i in range(1, 19)}
DR_IDS = {f"DR{i:02d}" for i in range(1, 11)}
REQUIRED_METRIC_CHECKS = {
    "formula",
    "input_contract",
    "source_qualification",
    "freshness",
    "coverage",
    "lineage",
    "point_in_time",
    "missing_data",
    "regression",
    "determinism",
    "scope",
    "performance",
}
RELEASE_GATES = {
    "reconciled_source_inventory",
    "production_schema_parity",
    "sql_and_process_contracts",
    "metric_inventory_and_algorithm_versions",
    "business_regression",
    "isolated_integration",
    "deterministic_replay",
    "idempotency_and_incremental",
    "point_in_time_and_lineage",
    "acl_rls",
    "performance_budget",
    "rollback",
    "protected_main",
    "owner_release_approval",
}
BOOTSTRAP_PREFIXES = ("architecture/", "scripts/", "tests/", ".github/", ".githooks/")
# Exact, non-deployable Deno diagnostic fixture; not a TypeScript application profile.
DOL_EDGE_DIAGNOSTIC = {
    "tests/fixtures/treasury_hosted_edge_probe.ts": (
        "a122e84811f04e98591ed6163ffac0f1d0ddf129cf42b831fb15e192cc462c81"
    ),
    "tests/fixtures/dol_hosted_edge_probe.ts": (
        "fc4d79ca4d9aa8fc9eeeed14e24adc30fb38d7b6e00184071014b97e7fde6ecd"
    ),
    "tests/fixtures/dol_edge_pdf_candidate.ts": (
        "908102ccdc1d62e497192d145214c60cad70dea5a14fdb9e6a90db2b3013b5b2"
    ),
    "tests/fixtures/dol_edge_pdf_candidate.lock": (
        "f27784c76e632a2abab026953dffaee3b23c8d4118db6974ec61be0d0f188468"
    ),
}
# Versioned Edge transport candidate; not an authorized runtime grant or release.
EDGE_TRANSPORT_CANDIDATES = {
    # Exact temporary TEST quota diagnostic template, not deployable to PROD.
    "scripts/eodhd_cutover_quota_probe.ts": (
        "4f5971921bea898683a5da353ee0751abb5e8f946736b751bcc0376ec995e0e4"
    ),
    "scripts/eodhd_provider_quota_guard.ts": (
        "7eb94cbe0d5b65cc22f4ab0ba9aa35ede56103690abede7a599a2ef307f41220"
    ),
    "infrastructure/supabase/treasury_worker_v1.ts": (
        "3025caf70690ac73e46eedab42e1d1c042403b413a27cc193a61a24b3cda5330"
    ),
    "infrastructure/supabase/treasury_worker_entrypoint_v1.ts": (
        "117a1f2798310b71b394a88b3df643213305265bdd92da340d247e41d9c52370"
    ),
}
BOOTSTRAP_FILES = {
    "README.md",
    "AGENTS.md",
    ".gitignore",
    ".gitleaksignore",
    "requirements-ci.txt",
    ".editorconfig",
    "pyproject.toml",
}


def validate(matrix):
    errors = []
    if matrix.get("mode") != "BOOTSTRAP_NOT_RECONCILED":
        errors.append("Reconciliation requires a reviewed executable gate, not a status edit")
    for key, expected, state, detail in (
        ("architecture", AR_IDS, "UNVERIFIED", "required_evidence"),
        ("models", DR_IDS, "NOT_RECONCILED", "required_checks"),
    ):
        rows = matrix.get(key, [])
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            errors.append(f"Invalid {key} matrix")
            continue
        ids = [row.get("id") for row in rows]
        if len(ids) != len(expected) or set(ids) != expected:
            errors.append(f"Incomplete or duplicated {key} IDs")
        for row in rows:
            if row.get("status") != state or not row.get(detail):
                errors.append(f"Unverified or missing evidence in {key}")
            if key == "models" and set(row.get("required_checks", [])) != REQUIRED_METRIC_CHECKS:
                errors.append("Incomplete business model quality checks")
    gates = matrix.get("release_gates", [])
    if set(gates) != RELEASE_GATES or len(gates) != len(RELEASE_GATES):
        errors.append("Incomplete or duplicated release gates")
    return errors


def allowed_bootstrap_path(name, procedural_paths=()):
    if name in {silver_path, gold_path}:
        return True  # Exact scoped research reader, dedicated SQL and integration gate.
    if name in {
        "infrastructure/security/treasury_claim_bridge_v1.sql",
        "infrastructure/security/eodhd_claim_bridge_v1.sql",
        "infrastructure/security/eodhd_claim_plan_v2.sql",
    }:
        return True  # Exact bridge, dedicated security and integration gate.
    if name in EODHD_CODEC:
        return True  # Exact optional closure, digest and regression checked below.
    if name in DOL_EDGE_DIAGNOSTIC or name in EDGE_TRANSPORT_CANDIDATES:
        return True  # Exact TEST fixture; integrity checked below.
    if name in procedural_paths:
        return True  # Contract, static and isolated PostgreSQL gates still mandatory.
    if name in LAYOUT_DOCS:
        return True  # Exact documentation-only paths, verified below.
    if name in {
        "business-radar/bronze/nbp/transport_status_v1.sql",
        "business-radar/bronze/nbp/dispatch_status_v1.sql",
        "business-radar/bronze/nbp/capture_hash_v1.sql",
        "business-radar/bronze/nbp/capture_evidence_v1.sql",
        "business-radar/bronze/bls/request_body_v1.sql",
    }:
        return True  # Explicitly bounded Bronze pilot, not production release.
    if name.lower().endswith((".sql", ".ts", ".js", ".sh", ".py", ".ipynb")):
        return name.startswith(("tests/", "scripts/", ".githooks/")) and not name.lower().endswith(
            (".ts", ".js", ".ipynb")
        )
    return name in BOOTSTRAP_FILES or name.startswith(BOOTSTRAP_PREFIXES)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", action="store_true")
    args = parser.parse_args()
    matrix = json.loads((ROOT / "architecture/quality-matrix.json").read_text())
    errors = validate(matrix)
    ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
    procedural = procedural_paths(ledger) | schema_paths(ledger)
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    errors.extend(
        "Unreconciled application source path (redacted)"
        for name in tracked
        if name and not allowed_bootstrap_path(name, procedural)
    )
    errors.extend(validate_layout(set(tracked)))
    errors.extend(validate_codec(tracked))
    errors.extend(validate_silver())
    errors.extend(validate_gold())
    for path, digest in (DOL_EDGE_DIAGNOSTIC | EDGE_TRANSPORT_CANDIDATES).items():
        artifact = ROOT / path
        if (
            path not in tracked
            or not artifact.is_file()
            or artifact.is_symlink()
            or hashlib.sha256(artifact.read_bytes()).hexdigest() != digest
        ):
            errors.append("Exact Edge artifact identity mismatch")
    if args.release:
        errors.append("RELEASE BLOCKED: executable production evidence gates not implemented")
    for error in errors:
        print("FAIL:", error)
    if errors:
        return 1
    print("PASS: 18 architecture requirements, 10 model families, 14 release gates declared")
    print("UNVERIFIED: actual atomic metric inventory, production algorithms and runtime evidence")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
