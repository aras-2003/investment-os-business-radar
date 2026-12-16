"""Validate public process contracts and migration identity, not production readiness."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path, PurePosixPath

if __package__:
    from scripts.check_bls_gold import profile_valid as gold_view_valid
    from scripts.check_bls_silver import profile_valid as research_view_valid
    from scripts.check_bronze_schema import schema_profile_valid
    from scripts.check_control_claim import claim_profile_valid
    from scripts.check_control_runtime import runtime_profile_valid
    from scripts.check_eodhd_codec import ARTIFACTS as EODHD_CODEC
    from scripts.process_profiles import (
        PURE_BATCH,
        PURE_PLPGSQL,
        append_profile_valid,
        pure_profile_valid,
    )
    from scripts.repository_layout import application_source_paths
else:
    from check_bls_gold import profile_valid as gold_view_valid
    from check_bls_silver import profile_valid as research_view_valid
    from check_bronze_schema import schema_profile_valid
    from check_control_claim import claim_profile_valid
    from check_control_runtime import runtime_profile_valid
    from check_eodhd_codec import ARTIFACTS as EODHD_CODEC
    from process_profiles import PURE_BATCH, PURE_PLPGSQL, append_profile_valid, pure_profile_valid
    from repository_layout import application_source_paths

ROOT = Path(__file__).resolve().parents[1]
LIMITS = {"atomic": 100, "domain": 200, "orchestration": 150}
SCOPES = {"bronze": "B", "silver": "S", "gold": "G", "control-plane": "C"}
TEXT_FIELDS = {
    "purpose",
    "algorithm",
    "scope",
    "trigger",
    "lineage",
    "idempotency",
    "transaction_boundary",
}


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def valid_path(path, prefix):
    return (
        isinstance(path, str)
        and path.startswith(prefix)
        and path.endswith(".sql")
        and bool(re.fullmatch(r"[a-zA-Z0-9_./-]+", path))
        and all(part not in {"", ".", ".."} for part in path.split("/"))
        and str(PurePosixPath(path)) == path
    )


def version_ok(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value))


def validate_processes(registry, tracked):
    errors = []
    if registry.get("contract_schema_version") != 1:
        errors.append("Unsupported process contract schema")
    rows = registry.get("processes")
    if not isinstance(rows, list) or not rows:
        return errors + ["Missing process contracts"]
    ids, sources, implementations = set(), set(), set()
    for row in rows:
        if not isinstance(row, dict):
            errors.append("Malformed process contract")
            continue
        key = row.get("id")
        layer = row.get("layer")
        kind = row.get("class")
        source = row.get("source")
        implementation = row.get("implementation")
        test = row.get("test")
        if (
            not isinstance(layer, str)
            or layer not in SCOPES
            or not isinstance(key, str)
            or not re.fullmatch(r"[BSGC]\.[A-Z0-9_]+\.[A-Z0-9_]+\.[0-9]+", key)
            or not key.startswith(SCOPES.get(layer, "") + ".")
        ):
            errors.append("Invalid process identity or layer")
        elif key in ids:
            errors.append("Duplicate process identity")
        else:
            ids.add(key)
        if not valid_path(source, f"business-radar/{layer}/") or source not in tracked:
            errors.append("Missing or invalid layer source")
        elif source in sources:
            errors.append("Duplicate source ownership")
        else:
            sources.add(source)
        if not isinstance(implementation, str) or not re.fullmatch(
            r"[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*", implementation
        ):
            errors.append("Invalid implementation identity")
        elif implementation in implementations:
            errors.append("Duplicate implementation identity")
        else:
            implementations.add(implementation)
        if not valid_path(test, "tests/fixtures/") or test not in tracked:
            errors.append("Missing tracked SQL test")
        if not version_ok(row.get("version")) or any(
            not nonempty(row.get(field)) for field in TEXT_FIELDS
        ):
            errors.append("Incomplete semantic contract")
        if not nonempty(row.get("type")):
            errors.append("Missing process type")
        for field in ("input_contract", "output_contract"):
            value = row.get(field)
            if not isinstance(value, dict) or not value:
                errors.append("Missing typed contract")
        deps = row.get("depends_on")
        effects = row.get("side_effects")
        if not isinstance(deps, list) or not all(nonempty(item) for item in deps):
            errors.append("Invalid process dependencies")
        elif len(deps) != len(set(deps)):
            errors.append("Duplicate process dependency")
        if not isinstance(effects, list) or not all(nonempty(item) for item in effects):
            errors.append("Invalid side effects")
        budget = row.get("resource_budget")
        fields = {"max_formatted_loc", "relation_reads", "writes", "network_calls"}
        if (
            not isinstance(kind, str)
            or kind not in LIMITS
            or not isinstance(budget, dict)
            or not fields <= budget.keys()
            or any(type(budget[k]) is not int or budget[k] < 0 for k in fields)
        ):
            errors.append("Invalid resource budget")
        elif not 0 < budget["max_formatted_loc"] <= LIMITS[kind]:
            errors.append("Process exceeds architecture LOC budget")
        if append_profile_valid(row) and row["dependency_fixture"] not in tracked:
            errors.append("Missing tracked append dependency fixture")
        if runtime_profile_valid(row) and "dependency_fixture" in row:
            if row["dependency_fixture"] not in tracked:
                errors.append("Missing runtime dependency fixture")
        if layer == "control-plane" and not (
            (
                row.get("test_profile") == "pure_plpgsql_v1"
                and row.get("type") == "PLAN"
                and kind == "atomic"
            )
            or schema_profile_valid(row)
            or claim_profile_valid(row)
            or runtime_profile_valid(row)
        ):
            errors.append("Unqualified control-plane effect profile")
        if not (
            pure_profile_valid(row)
            or research_view_valid(row)
            or gold_view_valid(row)
            or append_profile_valid(row)
            or schema_profile_valid(row)
            or claim_profile_valid(row)
            or runtime_profile_valid(row)
        ):
            errors.append("Unqualified process profile or status")
    return errors


def version_tuple(version):
    return tuple(int(part) for part in version.split("."))


def validate_migrations(ledger, registry, contents, tracked):
    errors = []
    if ledger.get("schema_version") != 1 or ledger.get("scope") != "PUBLIC_TEST_REHEARSAL_ONLY":
        errors.append("Invalid migration ledger scope")
    rows = ledger.get("migrations")
    if not isinstance(rows, list) or not rows:
        return errors + ["Missing migration entries"]
    processes = {
        row["id"]: row for row in registry["processes"] if isinstance(row, dict) and "id" in row
    }
    seen, paths, latest = set(), set(), {}
    prior_entries = {}
    for row in rows:
        if not isinstance(row, dict):
            errors.append("Malformed migration entry")
            continue
        key, path = row.get("id"), row.get("path")
        process_id = row.get("process_id")
        if not isinstance(key, str) or not re.fullmatch(r"[A-Z0-9-]+", key) or key in seen:
            errors.append("Invalid or duplicate migration identity")
            continue
        deps = row.get("depends_on")
        if (
            not isinstance(deps, list)
            or not all(isinstance(dep, str) and dep in seen for dep in deps)
            or len(deps) != len(set(deps))
        ):
            errors.append("Migration dependencies must precede entry")
        seen.add(key)
        if not valid_path(path, "business-radar/") or path in paths or path not in contents:
            errors.append("Invalid or duplicate migration path")
            continue
        paths.add(path)
        if not isinstance(process_id, str) or process_id not in processes:
            errors.append("Migration process is not registered")
            continue
        version = row.get("version")
        test = row.get("test")
        contract = row.get("contract")
        if (
            not version_ok(version)
            or not valid_path(test, "tests/fixtures/")
            or test not in tracked
            or not isinstance(contract, dict)
            or contract.get("id") != process_id
            or contract.get("source") != path
            or contract.get("version") != version
            or contract.get("test") != test
            or validate_processes({"contract_schema_version": 1, "processes": [contract]}, tracked)
        ):
            errors.append("Migration and process contract mismatch")
            continue
        previous = latest.get(process_id)
        if previous and (
            version_tuple(version) <= version_tuple(previous["version"])
            or previous["id"] not in (deps if isinstance(deps, list) else [])
        ):
            errors.append("Process versions must increase and depend on predecessor")
        if contract.get("test_profile") == PURE_BATCH:
            closure = [prior_entries.get(dep) for dep in deps]
            if any(dep is None for dep in closure):
                errors.append("Missing qualified batch dependency")
            else:
                called = {
                    dep["process_id"]: dep["contract"]["implementation"]
                    for dep in closure
                    if dep["process_id"] != process_id
                }
                if called != contract["dependency_calls"] or any(
                    dep["contract"].get("test_profile") not in {PURE_BATCH, PURE_PLPGSQL}
                    or not pure_profile_valid(dep["contract"])
                    for dep in closure
                ):
                    errors.append("Batch dependency identity or pure scope mismatch")
        prior_entries[key] = row
        latest[process_id] = row
        if row.get("sha256") != hashlib.sha256(contents[path]).hexdigest():
            errors.append("Migration content digest mismatch")
        if row.get("status") != "TEST_ONLY" or not nonempty(row.get("rollback")):
            errors.append("Unqualified migration state or missing rollback")
    if set(processes) != latest.keys() or paths != contents.keys():
        errors.append("Migration coverage mismatch")
    if any(processes[key] != row["contract"] for key, row in latest.items()):
        errors.append("Current process contract differs from latest migration snapshot")
    return errors


def validate_append_only(previous, current):
    old, new = previous.get("migrations"), current.get("migrations")
    if not isinstance(old, list) or not isinstance(new, list) or new[: len(old)] != old:
        return ["Historical migration entries cannot be edited or removed"]
    return []


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-sha")
    args = parser.parse_args()
    tracked = set(subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0"))
    registry = json.loads((ROOT / "architecture/processes.json").read_text())
    ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
    errors = validate_processes(registry, tracked)
    if not errors:
        # Exact offline codec closure is checked by check_quality; it is not SQL DDL.
        sql_sources = application_source_paths(tracked) - EODHD_CODEC.keys()
        contents = {name: (ROOT / name).read_bytes() for name in sql_sources}
        errors.extend(validate_migrations(ledger, registry, contents, tracked))
    if args.base_sha:
        if not re.fullmatch(r"[0-9a-f]{40}", args.base_sha):
            errors.append("Invalid baseline commit")
        else:
            baseline = subprocess.run(
                ["git", "show", f"{args.base_sha}:architecture/migrations.json"],
                cwd=ROOT,
                capture_output=True,
                check=False,
            )
            if baseline.returncode == 0:
                errors.extend(validate_append_only(json.loads(baseline.stdout), ledger))
            elif subprocess.run(
                ["git", "cat-file", "-e", f"{args.base_sha}^{{commit}}"],
                cwd=ROOT,
                capture_output=True,
                check=False,
            ).returncode:
                errors.append("Migration baseline unavailable")
            else:
                listing = subprocess.run(
                    [
                        "git",
                        "ls-tree",
                        "--name-only",
                        args.base_sha,
                        "architecture/migrations.json",
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    check=False,
                )
                if listing.returncode or listing.stdout:
                    errors.append("Migration baseline unreadable")
                else:
                    print("BOOTSTRAP: no ledger at base commit; first adoption requires review")
    for error in sorted(set(errors)):
        print("FAIL:", error)
    if not errors:
        print("PASS: public process contract inventory and TEST migration ledger")
        print("UNVERIFIED: production parity, runtime performance, full typed semantics")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
