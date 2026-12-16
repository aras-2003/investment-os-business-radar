"""Deterministic SQL-source measurements; no production DB access or identifiers in logs."""

import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

from pglast import prettify
from pglast.parser import parse_sql_json

from scripts.check_bronze_schema import (
    CONTROL_SINGLE_PROFILE,
    EODHD_TERMINAL_GUARD_PROFILE,
    ETFIQ_TERMINAL_GUARD_PROFILE,
    check_schema,
    schema_paths,
)
from scripts.check_control_runtime import check_runtime
from scripts.check_eodhd_bridge import EXACT_PATHS as EODHD_BRIDGE_PATHS
from scripts.check_eodhd_bridge import PLAN as EODHD_PLAN_PATH
from scripts.check_plpgsql import format_function, inspect_function
from scripts.check_pure_plpgsql import function_body, options
from scripts.check_sql import ADAPTER_FIXTURES, CATALOG_EXPORTS, strings, walk
from scripts.check_treasury_control_candidate import FINALIZER, FIXTURES
from scripts.check_worker_claim_bridge import PATH as BRIDGE_PATH
from scripts.process_profiles import dependency_fixtures, procedural_paths

ROOT = Path(__file__).resolve().parents[1]
COUNTS = {
    "select_nodes": "SelectStmt",
    "join_nodes": "JoinExpr",
    "case_nodes": "CaseExpr",
    "boolean_nodes": "BoolExpr",
    "function_calls": "FuncCall",
    "relation_accesses": "RangeVar",
}


def measure(body):
    tree = json.loads(parse_sql_json(body))
    formatted = prettify(body, safety_belt=True, compact_lists_margin=100)
    nodes = list(walk(tree))
    counts = Counter(k for k, _ in nodes)
    calls = {
        tuple(strings(v.get("funcname", [])))
        for k, v in nodes
        if k == "FuncCall" and isinstance(v, dict)
    }
    relations = {
        (v.get("schemaname", ""), v.get("relname", ""))
        for k, v in nodes
        if k == "RangeVar" and isinstance(v, dict)
    }
    raw_lines = body.splitlines()
    result = {
        "chars": len(body),
        "raw_nonblank_loc": sum(bool(line.strip()) for line in raw_lines),
        "max_raw_line_chars": max(map(len, raw_lines), default=0),
        "formatted_loc": sum(bool(line.strip()) for line in formatted.splitlines()),
        "distinct_call_names": len(calls),
        "distinct_relation_names": len(relations),
        "normalized_body_hash": hashlib.sha256(formatted.encode()).hexdigest(),
    }
    result.update({label: counts[node] for label, node in COUNTS.items()})
    return result


def summarize(artifacts):
    measurements = []
    unsupported = 0
    for sql in artifacts:
        tree = json.loads(parse_sql_json(sql))
        for key, node in walk(tree):
            if key != "CreateFunctionStmt":
                continue
            opts = {
                item["DefElem"]["defname"]: item["DefElem"].get("arg", {})
                for item in node.get("options", [])
                if "DefElem" in item
            }
            language = opts.get("language", {}).get("String", {}).get("sval", "")
            body = strings(opts.get("as", {}).get("List", {}).get("items", []))
            if language != "sql" or len(body) != 1:
                unsupported += 1
                continue
            measurements.append(measure(body[0]))
    hashes = Counter(m["normalized_body_hash"] for m in measurements)
    totals = {k: sum(m[k] for m in measurements) for k in COUNTS}
    totals.update(
        {
            "sql_definitions_measured": len(measurements),
            "unsupported_definitions": unsupported,
            "max_body_chars": max((m["chars"] for m in measurements), default=0),
            "max_raw_line_chars": max((m["max_raw_line_chars"] for m in measurements), default=0),
            "max_formatted_loc": max((m["formatted_loc"] for m in measurements), default=0),
            "bodies_over_10000_chars": sum(m["chars"] > 10000 for m in measurements),
            "lines_over_1000_chars": sum(m["max_raw_line_chars"] > 1000 for m in measurements),
            "duplicate_normalized_body_groups": sum(n > 1 for n in hashes.values()),
        }
    )
    return totals


def measure_procedural(sql):
    formatted = format_function(sql)
    node = json.loads(parse_sql_json(formatted))["stmts"][0]["stmt"]["CreateFunctionStmt"]
    body = function_body(options(node))
    return {
        **inspect_function(sql),
        "formatted_loc": sum(bool(line.strip()) for line in body.splitlines()),
    }


def measure_receipt_route(sql):
    statements = [row["stmt"] for row in json.loads(parse_sql_json(sql))["stmts"]]
    if len(statements) != 4 or [next(iter(row)) for row in statements] != [
        "DoStmt",
        "CreateTrigStmt",
        "CreateTrigStmt",
        "CreateTrigStmt",
    ]:
        raise ValueError("Unexpected registered receipt routing statement shape")
    return {
        "statements": len(statements),
        "triggers": 3,
        "raw_nonblank_loc": sum(bool(line.strip()) for line in sql.splitlines()),
        "sha256": hashlib.sha256(sql.encode()).hexdigest(),
    }


def main():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
    procedural = procedural_paths(ledger)
    fixtures = dependency_fixtures(ledger)
    dol_gold_paths = {
        name
        for name, contract in procedural.items()
        if contract.get("test_profile") == "bounded_dol_gold_history_context_v1"
    }
    single_schemas = {
        name: contract
        for name, contract in schema_paths(ledger).items()
        if contract.get("test_profile")
        in {CONTROL_SINGLE_PROFILE, ETFIQ_TERMINAL_GUARD_PROFILE, EODHD_TERMINAL_GUARD_PROFILE}
    }
    paths = [
        ROOT / name
        for name in tracked
        if name.lower().endswith(".sql")
        and name not in (CATALOG_EXPORTS | ADAPTER_FIXTURES)
        and name not in procedural
        and name not in single_schemas
        and name not in fixtures
        and name not in FIXTURES
        and name != BRIDGE_PATH
        and name not in EODHD_BRIDGE_PATHS
    ]
    try:
        result = summarize(
            [p.read_text() for p in paths]
            + [(ROOT / name).read_text() for name in sorted(dol_gold_paths)]
        )
        result["dol_gold_sql_definitions_measured"] = len(dol_gold_paths)
        route_paths = {
            name
            for name, contract in procedural.items()
            if contract.get("test_profile") == "bounded_nbp_receipt_route_v1"
        }
        route_metrics = [measure_receipt_route((ROOT / name).read_text()) for name in route_paths]
        result["receipt_route_ddl_measured"] = len(route_metrics)
        result["receipt_route_ddl_statements"] = sum(row["statements"] for row in route_metrics)
        result["receipt_route_triggers"] = sum(row["triggers"] for row in route_metrics)
        result_schema_paths = {
            name
            for name, contract in procedural.items()
            if contract.get("test_profile") == "bounded_eodhd_result_schema_v1"
        }
        result_schema_statements = 0
        for name in sorted(result_schema_paths):
            sql = (ROOT / name).read_text()
            if check_runtime(sql, procedural[name]):
                raise ValueError("Unqualified EODHD result schema")
            result_schema_statements += len(json.loads(parse_sql_json(sql))["stmts"])
        result["eodhd_result_schema_measured"] = len(result_schema_paths)
        result["eodhd_result_schema_statements"] = result_schema_statements
        measurements = [
            measure_procedural((ROOT / name).read_text())
            for name in (set(procedural) | {FINALIZER})
            - route_paths
            - dol_gold_paths
            - result_schema_paths
        ]
        for name, contract in single_schemas.items():
            sql = (ROOT / name).read_text()
            if check_schema(sql, contract):
                raise ValueError("Unqualified execution guard schema")
            guard = sql[sql.index("CREATE FUNCTION ") : sql.index("REVOKE ALL ON FUNCTION ")]
            measurements.append(measure_procedural(guard))
        result["bls_scope_schema_measured"] = sum(
            row["test_profile"] == CONTROL_SINGLE_PROFILE for row in single_schemas.values()
        )
        result["etfiq_scope_guard_measured"] = sum(
            row["test_profile"] == ETFIQ_TERMINAL_GUARD_PROFILE for row in single_schemas.values()
        )
        result["eodhd_scope_guard_measured"] = sum(
            row["test_profile"] == EODHD_TERMINAL_GUARD_PROFILE for row in single_schemas.values()
        )
        if EODHD_PLAN_PATH in tracked:
            plan_sql = (ROOT / EODHD_PLAN_PATH).read_text()
            result["eodhd_plan_successor"] = {
                **inspect_function(plan_sql),
                "raw_loc": sum(bool(line.strip()) for line in plan_sql.splitlines()),
            }
        result["procedural_definitions_measured"] = len(measurements)
        result["max_procedural_nesting"] = max((m["nesting"] for m in measurements), default=0)
        result["max_procedural_formatted_loc"] = max(
            (m["formatted_loc"] for m in measurements), default=0
        )
    except Exception:
        print("FAIL: SQL metric extraction failed (redacted)")
        return 1
    print(json.dumps(result, sort_keys=True))
    print("UNVERIFIED: actual production functions, runtime calls and semantic layer mapping")
    return int(bool(result["unsupported_definitions"]))


if __name__ == "__main__":
    raise SystemExit(main())
