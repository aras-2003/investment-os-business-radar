"""Deterministic SQL-source measurements; no production DB access or identifiers in logs."""

import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

from pglast import prettify
from pglast.parser import parse_sql_json

from scripts.check_sql import ADAPTER_FIXTURES, CATALOG_EXPORTS, strings, walk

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


def main():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    paths = [
        ROOT / name
        for name in tracked
        if name.lower().endswith(".sql") and name not in (CATALOG_EXPORTS | ADAPTER_FIXTURES)
    ]
    try:
        result = summarize([p.read_text() for p in paths])
    except Exception:
        print("FAIL: SQL metric extraction failed (redacted)")
        return 1
    print(json.dumps(result, sort_keys=True))
    print(
        "UNVERIFIED: actual production functions, runtime calls, semantic layer mapping and PL/pgSQL"
    )
    return int(bool(result["unsupported_definitions"]))


if __name__ == "__main__":
    raise SystemExit(main())
