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
AUTHORITY = "tests/fixtures/nbp_authority_candidate.sql"
AUTHORITY_MOCK = "tests/fixtures/nbp_authority_mock.sql"
AUTHORITY_SHA256 = "1bee6d1439fef2bf0bdcaa0e3b3a00adaa942b1925be7acc9a4a188b7087fdbe"
AUTHORITY_MOCK_SHA256 = "253cf9f66092920accb248a7621c0a159a20f0cb7c23a5b5c26278617a27b0ed"
COMPLETION = "tests/fixtures/nbp_completion_candidate.sql"
COMPLETION_DEPS = "tests/fixtures/nbp_completion_dependencies.sql"
COMPLETION_SHA256 = "dd4f657610ac35e0ce891993e5138ca0f99f103b5bbf3188f42d98e2c52b5488"
COMPLETION_DEPS_SHA256 = "f2e0a8ef3371d2c0daa261c6fe0af7d53c0bdddba11e2d65ff6f9ee4eb04f572"
MOCK_SHA256 = "d76985b6372ff88856f476feb5ebf5c10c842cde1b4b7769bda04cd6c838a1a4"


def options(node):
    return {
        item["DefElem"]["defname"]: item["DefElem"].get("arg", {})
        for item in node.get("options", [])
    }


def lexical_tokens(sql):
    # Scan the dollar-quoted procedural body separately; preserve token spelling
    # and string literal content exactly, ignoring only inter-token whitespace.
    sections = sql.split("$$")
    if len(sections) != 3:
        raise ValueError("Expected one dollar-quoted procedural body")
    return [[part[token.start : token.end + 1] for token in scan(part)] for part in sections]


def validate_candidate(sql, *, authority=False, completion=False):
    expected_digest = AUTHORITY_SHA256 if authority else CANDIDATE_SHA256
    expected_name = (
        "br_bronze_nbp_dispatch_authorized_v1" if authority else "br_bronze_nbp_enqueue_pair_v1"
    )
    if completion:
        expected_digest = COMPLETION_SHA256
        expected_name = "br_bronze_nbp_finish_due_v1"
    errors = []
    if hashlib.sha256(sql.encode()).hexdigest() != expected_digest:
        errors.append("Candidate bytes differ from reviewed fixture")
    statements = [item["stmt"] for item in json.loads(parse_sql_json(sql))["stmts"]]
    if [next(iter(stmt)) for stmt in statements] != ["CreateFunctionStmt", "GrantStmt"]:
        return ["Candidate must contain exactly one function and its ACL revoke"]
    node = statements[0]["CreateFunctionStmt"]
    opts = options(node)
    if (
        strings(node["funcname"]) != ["investment_os_internal", expected_name]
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
    limit = 150 if completion else 100
    if sum(bool(line.strip()) for line in body.splitlines()) > limit:
        errors.append("Candidate body exceeds declared LOC")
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
    errors = validate_candidate((ROOT / CANDIDATE).read_text()) + validate_mock(
        (ROOT / MOCK).read_text()
    )
    errors.extend(validate_candidate((ROOT / AUTHORITY).read_text(), authority=True))
    mock = (ROOT / AUTHORITY_MOCK).read_text()
    if hashlib.sha256(mock.encode()).hexdigest() != AUTHORITY_MOCK_SHA256:
        errors.append("Authority mock differs from reviewed fixture")
    if any(key == "CreateExtensionStmt" for key, _ in walk(json.loads(parse_sql_json(mock)))):
        errors.append("Authority mock must never enable networking")
    errors.extend(validate_candidate((ROOT / COMPLETION).read_text(), completion=True))
    deps = (ROOT / COMPLETION_DEPS).read_text()
    if hashlib.sha256(deps.encode()).hexdigest() != COMPLETION_DEPS_SHA256:
        errors.append("Completion dependencies differ from reviewed fixture")
    if any(key == "CreateExtensionStmt" for key, _ in walk(json.loads(parse_sql_json(deps)))):
        errors.append("Completion fixtures must not enable networking")
    return errors
