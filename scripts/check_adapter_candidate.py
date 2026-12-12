"""Exact-path qualification for two non-deployable transport fixtures."""

import hashlib
import json
from pathlib import Path

from pglast.parser import parse_sql_json

from scripts.check_plpgsql import format_function, inspect_function
from scripts.check_sql import strings, walk

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = "tests/fixtures/nbp_adapter_candidate.sql"
MOCK = "tests/fixtures/nbp_adapter_mock.sql"
MOCK_SHA256 = "d76985b6372ff88856f476feb5ebf5c10c842cde1b4b7769bda04cd6c838a1a4"


def options(node):
    return {
        item["DefElem"]["defname"]: item["DefElem"].get("arg", {})
        for item in node.get("options", [])
    }


def validate_candidate(sql):
    errors = []
    statements = [item["stmt"] for item in json.loads(parse_sql_json(sql))["stmts"]]
    if [next(iter(stmt)) for stmt in statements] != ["CreateFunctionStmt", "GrantStmt"]:
        return ["Candidate must contain exactly one function and its ACL revoke"]
    node = statements[0]["CreateFunctionStmt"]
    opts = options(node)
    if (
        strings(node["funcname"]) != ["investment_os_internal", "br_bronze_nbp_enqueue_pair_v1"]
        or node.get("replace", False)
        or opts.get("language", {}).get("String", {}).get("sval") != "plpgsql"
        or opts.get("volatility", {}).get("String", {}).get("sval") != "volatile"
        or opts.get("security", {}).get("Boolean", {}).get("boolval", False)
        or statements[1]["GrantStmt"].get("is_grant", False)
    ):
        errors.append("Unexpected candidate identity, volatility or ACL")
    measures = inspect_function(sql)
    if measures["nesting"] > 3 or measures["dynamic_statements"]:
        errors.append("Candidate nesting or dynamic SQL rejected")
    formatted = format_function(sql)
    if sql.strip() != formatted.strip():
        print("CANDIDATE_CANONICAL_START")
        print(formatted)
        print("CANDIDATE_CANONICAL_END")
        errors.append("Noncanonical candidate PL/pgSQL formatting")
    body = strings(opts["as"]["List"]["items"])[0]
    if sum(bool(line.strip()) for line in body.splitlines()) > 100:
        errors.append("Candidate body exceeds 100 LOC")
    return errors


def validate_mock(sql):
    errors = []
    if hashlib.sha256(sql.encode()).hexdigest() != MOCK_SHA256:
        errors.append("Offline mock bytes differ from reviewed fixture")
    ast = json.loads(parse_sql_json(sql))
    nodes = [value for key, value in walk(ast) if key == "CreateFunctionStmt"]
    if len(nodes) != 1 or strings(nodes[0]["funcname"]) != ["net", "http_get"]:
        errors.append("Unexpected offline mock function")
    if any(key == "CreateExtensionStmt" for key, _ in walk(ast)):
        errors.append("Offline mock must never enable networking")
    return errors


def validate():
    return validate_candidate((ROOT / CANDIDATE).read_text()) + validate_mock(
        (ROOT / MOCK).read_text()
    )
