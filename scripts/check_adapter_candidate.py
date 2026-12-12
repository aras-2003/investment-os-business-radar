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
COMPLETION_SHA256 = "4209781302729bcc4354305836f75b4f7c047a6f954e9bcd9125437fc9ace993"
COMPLETION_DEPS_SHA256 = "cb286c89ffb5d3e882eb93e52f8c38b2f07b0c8939d4b954fe967d697613d3bc"
MOCK_SHA256 = "d76985b6372ff88856f476feb5ebf5c10c842cde1b4b7769bda04cd6c838a1a4"


WORKER_CANDIDATES = {
    "tests/fixtures/nbp_finalize_candidate.sql": (
        "br_bronze_nbp_finalize_v1",
        "cac2a9feb8cb861b6a569926f6a70c72d72dc0c9a69846b405bf33032a115f2d",
    ),
    "tests/fixtures/nbp_smoke_candidate.sql": (
        "br_bronze_nbp_finish_smoke_v1",
        "6781491867b3387e052a49c33bfe65d47dbd23419be126c8d7d2ff23303d2684",
    ),
    "tests/fixtures/nbp_worker_candidate.sql": (
        "br_bronze_nbp_worker_tick_v1",
        "fde00a0b9c19b0ba1f9220ea7529674558c04fe481d90ca9b00ba7e4640ecb2d",
    ),
}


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


def validate_candidate(sql, *, authority=False, completion=False, worker=None):
    expected_digest = AUTHORITY_SHA256 if authority else CANDIDATE_SHA256
    expected_name = (
        "br_bronze_nbp_dispatch_authorized_v1" if authority else "br_bronze_nbp_enqueue_pair_v1"
    )
    if completion:
        expected_digest = COMPLETION_SHA256
        expected_name = "br_bronze_nbp_finish_due_v1"
    if worker is not None:
        expected_name, expected_digest = WORKER_CANDIDATES[worker]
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
        errors.append(f"{expected_name}: candidate tokens differ from canonical PL/pgSQL")
        for section, (before, after) in enumerate(zip(lexical_tokens(sql), lexical_tokens(formatted))):
            for index, (left, right) in enumerate(zip(before, after)):
                if left != right:
                    errors.append(f"Formatting mismatch at section {section}, token {index}")
                    break
    if any(len(line) > 120 or "\t" in line for line in sql.splitlines()):
        errors.append("Candidate must preserve readable line wrapping")
    if inspect_function(formatted) != measures:
        errors.append("Formatting changed procedural structure")
    body = strings(opts["as"]["List"]["items"])[0]
    limit = 150 if completion or worker is not None else 100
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
    for path in WORKER_CANDIDATES:
        errors.extend(validate_candidate((ROOT / path).read_text(), worker=path))
    deps = (ROOT / COMPLETION_DEPS).read_text()
    if hashlib.sha256(deps.encode()).hexdigest() != COMPLETION_DEPS_SHA256:
        errors.append("Completion dependencies differ from reviewed fixture")
    if any(key == "CreateExtensionStmt" for key, _ in walk(json.loads(parse_sql_json(deps)))):
        errors.append("Completion fixtures must not enable networking")
    return errors
