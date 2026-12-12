"""Exact non-deployable Treasury control completion fixture gate."""

import hashlib
import json
from pathlib import Path

from pglast.parser import parse_sql_json

from scripts.check_plpgsql import format_function, inspect_function
from scripts.check_sql import strings, walk

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = {
    "tests/fixtures/bronze_control_attempt_candidate.sql": (
        "d9b31b36e1688c6adc5cc6a0947165071da112dca39aeeea2b6a8ceaebab0d83"
    ),
    "tests/fixtures/treasury_control_finalize_candidate.sql": (
        "cfe296e14a263b448dddb76d81b4d7e3b29ccd3673d453f11ed4e4b557f7d7ce"
    ),
    "tests/fixtures/treasury_control_response_mock.sql": (
        "6fecb2936d2fb8c4cbbf4a7bb15e653b243c9fb838cf91b9e0bc85fa3ca28730"
    ),
}
FINALIZER = "tests/fixtures/treasury_control_finalize_candidate.sql"


def validate():
    errors = []
    for path, digest in FIXTURES.items():
        raw = (ROOT / path).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            errors.append("Treasury control fixture identity mismatch")
        try:
            sql = raw.decode()
            statements = [item["stmt"] for item in json.loads(parse_sql_json(sql))["stmts"]]
            if any(key == "CreateExtensionStmt" for key, _ in walk(statements)):
                errors.append("Treasury fixture cannot enable extensions")
            if path != FINALIZER:
                continue
            if [next(iter(stmt)) for stmt in statements] != ["CreateFunctionStmt", "GrantStmt"]:
                errors.append("Treasury finalizer must contain only function and revoke")
                continue
            node = statements[0]["CreateFunctionStmt"]
            opts = {
                item["DefElem"]["defname"]: item["DefElem"].get("arg", {})
                for item in node.get("options", [])
            }
            if (
                strings(node["funcname"])
                != ["investment_os_internal", "br_bronze_treasury_finalize_control_v1"]
                or node.get("replace", False)
                or opts.get("language", {}).get("String", {}).get("sval") != "plpgsql"
                or opts.get("volatility", {}).get("String", {}).get("sval") != "volatile"
                or opts.get("security", {}).get("Boolean", {}).get("boolval", False)
                or statements[1]["GrantStmt"].get("is_grant", False)
            ):
                errors.append("Treasury finalizer identity or ACL mismatch")
            measures = inspect_function(sql)
            if inspect_function(format_function(sql)) != measures:
                errors.append("Treasury finalizer formatter changed procedural structure")
            if measures["nesting"] > 3 or measures["dynamic_statements"]:
                errors.append("Treasury finalizer nesting or dynamic SQL rejected")
            body = strings(opts["as"]["List"]["items"])[0]
            if sum(bool(line.strip()) for line in body.splitlines()) > 150:
                errors.append("Treasury finalizer exceeds LOC budget")
            if any(len(line) > 120 or "\t" in line for line in sql.splitlines()):
                errors.append("Treasury finalizer readability violation")
        except Exception:
            errors.append("Treasury control fixture parsing failed")
    return errors
