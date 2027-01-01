"""Parser-based bootstrap SQL checks. Not a full PostgreSQL semantic or PL/pgSQL audit."""

import json
import subprocess
from pathlib import Path

from pglast import prettify
from pglast.parser import parse_plpgsql_json, parse_sql_json

ROOT = Path(__file__).resolve().parents[1]
CATALOG_EXPORTS = {"scripts/export_function_manifest.sql", "scripts/export_schema_manifest.sql"}
ADAPTER_FIXTURES = {
    "tests/fixtures/bls_employment_candidate.sql",
    "tests/fixtures/bls_completion_candidate.sql",
    "tests/fixtures/nbp_adapter_candidate.sql",
    "tests/fixtures/nbp_adapter_mock.sql",
    "tests/fixtures/nbp_authority_candidate.sql",
    "tests/fixtures/nbp_authority_mock.sql",
    "tests/fixtures/nbp_completion_candidate.sql",
    "tests/fixtures/nbp_completion_dependencies.sql",
    "tests/fixtures/nbp_finalize_candidate.sql",
    "tests/fixtures/nbp_smoke_candidate.sql",
    "tests/fixtures/nbp_worker_candidate.sql",
    "tests/fixtures/p02_family_isolation_parser_doubles.sql",
    "tests/fixtures/p02_null_percent_parser_double.sql",
    "tests/fixtures/p02_attempt_due_guard_candidate.sql",
    "tests/fixtures/p02_attempt_split_candidate.sql",
}
CLOCKS = {
    "now",
    "clock_timestamp",
    "statement_timestamp",
    "transaction_timestamp",
    "random",
    "nextval",
    "setval",
}
WRITES = {"InsertStmt", "UpdateStmt", "DeleteStmt", "MergeStmt", "TruncateStmt"}
LIMITS = {"atomic": 100, "domain": 200, "orchestration": 150}


def walk(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key, child
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def strings(values):
    return [value["String"]["sval"] for value in values if "String" in value]


def function_checks(node, kind="atomic"):
    errors = []
    opts = {
        item["DefElem"]["defname"]: item["DefElem"].get("arg", {})
        for item in node.get("options", [])
        if "DefElem" in item
    }
    language = opts.get("language", {}).get("String", {}).get("sval", "")
    if opts.get("security", {}).get("Boolean", {}).get("boolval", False):
        errors.append("SECURITY DEFINER needs dedicated reviewed exception")
    body = strings(opts.get("as", {}).get("List", {}).get("items", []))
    if language == "plpgsql":
        errors.append("PL/pgSQL canonical formatting and semantic checks not yet qualified")
        return errors
    if language != "sql" or len(body) != 1:
        return errors + ["Unsupported SQL function body or language"]
    formatted = prettify(body[0], safety_belt=True, compact_lists_margin=100)
    loc = sum(bool(line.strip()) for line in formatted.splitlines())
    if loc > LIMITS[kind]:
        errors.append("Formatted LOC exceeds declared function class")
    body_ast = json.loads(parse_sql_json(body[0]))
    for key, item in walk(body_ast):
        if kind == "atomic" and key in WRITES:
            errors.append("Write in atomic computation")
        if key == "FuncCall" and isinstance(item, dict):
            names = strings(item.get("funcname", []))
            if kind == "atomic" and names and names[-1].lower() in CLOCKS:
                errors.append("Implicit clock or nondeterministic call")
        if kind == "atomic" and key == "SQLValueFunction":
            errors.append("Implicit SQL time/session value")
    return errors


def analyze(sql, kind="atomic"):
    ast = json.loads(parse_sql_json(sql))
    errors = []
    for key, node in walk(ast):
        if key == "CreateFunctionStmt":
            errors.extend(function_checks(node, kind))
            opts = node.get("options", [])
            if any(
                x.get("DefElem", {}).get("defname") == "language"
                and x["DefElem"].get("arg", {}).get("String", {}).get("sval") == "plpgsql"
                for x in opts
            ):
                parse_plpgsql_json(sql)
    return errors


def main():
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    from scripts.check_bls_gold import PATH as gold_path
    from scripts.check_bls_gold import validate as validate_gold
    from scripts.check_bls_silver import PATH as silver_path
    from scripts.check_bls_silver import validate as validate_silver
    from scripts.check_bounded_append import check_function as check_append
    from scripts.check_bronze_schema import check_schema, schema_paths
    from scripts.check_control_claim import check_claim, claim_paths
    from scripts.check_control_runtime import check_runtime, runtime_paths
    from scripts.check_eodhd_bridge import EXACT_PATHS as eodhd_bridge_paths
    from scripts.check_eodhd_bridge import validate as validate_eodhd_bridge
    from scripts.check_pure_plpgsql import check_function
    from scripts.check_treasury_control_candidate import FIXTURES as treasury_fixtures
    from scripts.check_treasury_control_candidate import validate as validate_treasury
    from scripts.check_worker_claim_bridge import PATH as bridge_path
    from scripts.check_worker_claim_bridge import validate as validate_bridge
    from scripts.process_profiles import append_paths, dependency_fixtures, plpgsql_paths
    from scripts.run_etfiq_batch_route import (
        validate_family_candidate,
        validate_family_parser_fixture,
        validate_null_percent_candidate,
    )

    ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
    procedural = plpgsql_paths(ledger)
    append = append_paths(ledger)
    schemas = schema_paths(ledger)
    claims = claim_paths(ledger)
    runtimes = runtime_paths(ledger)
    fixtures = dependency_fixtures(ledger)
    errors = []
    count = 0
    for name in paths:
        if name in {silver_path, gold_path}:
            continue  # Dedicated exact view gate below.
        if name == bridge_path or name in eodhd_bridge_paths:
            continue  # Dedicated exact security bridge gate below.
        if name in fixtures:
            continue  # Validated with digest and isolated runtime by append profile.
        if name in ADAPTER_FIXTURES or name in treasury_fixtures:
            continue  # Exact TEST fixtures, validated below by their dedicated gate.
        if name in CATALOG_EXPORTS:
            continue  # psql template; executed by isolated integration tests.
        if not name.lower().endswith(".sql"):
            continue
        count += 1
        if name in schemas:
            try:
                errors.extend(check_schema((ROOT / name).read_text(), schemas[name]))
            except Exception:
                errors.append("Registered Bronze schema profile failed (redacted)")
            continue
        if name in runtimes:
            try:
                errors.extend(check_runtime((ROOT / name).read_text(), runtimes[name]))
            except Exception:
                errors.append("Registered runtime profile failed (redacted)")
            continue
        if name in claims:
            try:
                errors.extend(check_claim((ROOT / name).read_text(), claims[name]))
            except Exception:
                errors.append("Registered claim profile failed (redacted)")
            continue
        if name in append:
            try:
                errors.extend(check_append((ROOT / name).read_text(), append[name]))
                from scripts.run_bounded_append import verify_fixture

                verify_fixture(append[name])
            except Exception:
                errors.append("Registered append profile failed (redacted)")
            continue
        if name in procedural:
            try:
                errors.extend(check_function((ROOT / name).read_text(), procedural[name]))
            except Exception:
                errors.append("Registered procedural profile failed (redacted)")
            continue
        if not name.startswith("tests/fixtures/") and name not in {
            "business-radar/bronze/nbp/transport_status_v1.sql",
            "business-radar/bronze/nbp/dispatch_status_v1.sql",
            "business-radar/bronze/nbp/capture_hash_v1.sql",
            "business-radar/bronze/nbp/capture_evidence_v1.sql",
            "business-radar/bronze/bls/request_body_v1.sql",
        }:
            errors.append("Unreconciled SQL artifact (redacted)")
        try:
            errors.extend(analyze((ROOT / name).read_text()))
        except Exception:
            errors.append("SQL parser/formatter rejected artifact (redacted)")
    from scripts.check_adapter_candidate import validate

    errors.extend(validate())
    from scripts.check_bls_candidate import validate as validate_bls

    errors.extend(validate_bls())
    errors.extend(validate_treasury())
    errors.extend(validate_bridge())
    errors.extend(validate_eodhd_bridge(paths))
    errors.extend(validate_silver())
    errors.extend(validate_gold())
    try:
        errors.extend(validate_family_parser_fixture())
        errors.extend(validate_family_candidate(ledger))
    except Exception:
        errors.append("ETFIQ family candidate or parser fixture qualification failed (redacted)")
    errors.extend(validate_null_percent_candidate(ledger))
    for error in errors:
        print("FAIL:", error)
    print(f"SQL artifacts checked: {count}; production contract reconciliation UNVERIFIED")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
