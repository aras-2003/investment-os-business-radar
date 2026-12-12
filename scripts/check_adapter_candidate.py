"""Exact-path qualification for two non-deployable transport fixtures."""

import hashlib
import json
from pathlib import Path

from pglast.parser import parse_sql_json, scan

from scripts.check_plpgsql import format_function, inspect_function
from scripts.check_sql import strings, walk

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = "tests/fixtures/nbp_adapter_candidate.sql"
MOCK = "tests/fixtures/nbp_adapter_mock.sql"
CANDIDATE_SHA256 = "b3258ddbedab2be6ee82d45d4901f8d5409b421ca8d1b4152be7871a63a9727f"
MOCK_SHA256 = "d76985b6372ff88856f476feb5ebf5c10c842cde1b4b7769bda04cd6c838a1a4"


def options(node):
    return {
        item["DefElem"]["defname"]: item["DefElem"].get("arg", {})
        for item in node.get("options", [])
    }


def lexical_tokens(sql):
    # Scan the dollar-quoted procedural body separately; preserve token spelling
    # and string literal content exactly, ignoring only inter-token whitespace.
    sections = sql.split("$")
    if len(sections) != 3:
        raise ValueError("Expected one dollar-quoted procedural body")
    return [
        [part[token.start : token.end + 1] for token in scan(part)]
        for part in sections
    ]


def validate_candidate(sql):
    errors = []
    if hashlib.sha256(sql.encode()).hexdigest() != CANDIDATE_SHA256:
        errors.append("Candidate bytes differ from reviewed fixture")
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
    if lexical_tokens(sql) != lexical_tokens(formatted):
        errors.append("Candidate tokens differ from canonical PL/pgSQL")
    if any(len(line) > 120 or "\t" in line for line in sql.splitlines()):
        errors.append("Candidate must preserve readable line wrapping")
    if inspect_function(formatted) != measures:
        errors.append("Formatting changed procedural structure")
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
