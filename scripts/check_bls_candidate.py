"""Bounded offline BLS parser fixture; no application or network admission."""

import hashlib
import json
from pathlib import Path

from pglast.parser import parse_sql_json

from scripts.check_plpgsql import inspect_function
from scripts.check_sql import strings, walk

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = "tests/fixtures/bls_employment_candidate.sql"
DIGEST = "4e1ea34f2ab61d4818961e4cfdd1eee78d73c819fcae5a89afd2ff1a38222fcc"


def validate_parser():
    sql = (ROOT / CANDIDATE).read_text()
    if hashlib.sha256(sql.encode()).hexdigest() != DIGEST:
        return ["BLS fixture digest mismatch"]
    statements = [item["stmt"] for item in json.loads(parse_sql_json(sql))["stmts"]]
    if [next(iter(stmt)) for stmt in statements] != [
        "CreateSchemaStmt",
        "CreateFunctionStmt",
        "GrantStmt",
        "GrantStmt",
    ]:
        return ["Unexpected BLS fixture statement"]
    node = statements[1]["CreateFunctionStmt"]
    opts = {item["DefElem"]["defname"]: item["DefElem"].get("arg", {}) for item in node["options"]}
    errors = []
    if (
        strings(node["funcname"]) != ["bls_fixture", "parse_employment_v1"]
        or opts["language"]["String"]["sval"] != "plpgsql"
        or opts["volatility"]["String"]["sval"] != "immutable"
        or opts.get("security", {}).get("Boolean", {}).get("boolval", False)
        or node.get("replace", False)
        or any(stmt["GrantStmt"].get("is_grant", False) for stmt in statements[2:])
    ):
        errors.append("Unexpected BLS fixture function or ACL")
    measures = inspect_function(sql)
    if measures["nesting"] > 3 or measures["dynamic_statements"]:
        errors.append("BLS fixture nesting or dynamic SQL rejected")
    body = strings(opts["as"]["List"]["items"])[0]
    if sum(bool(line.strip()) for line in body.splitlines()) > 100:
        errors.append("BLS fixture exceeds atomic LOC budget")
    if any(key == "CreateExtensionStmt" for key, _ in walk(statements)):
        errors.append("BLS fixture must not enable network extensions")
    return errors


def validate_completion():
    sql = (ROOT / "tests/fixtures/bls_completion_candidate.sql").read_text()
    deps = (ROOT / "tests/fixtures/bls_completion_dependencies.sql").read_text()
    if (
        hashlib.sha256(sql.encode()).hexdigest()
        != "d6b778c0ca98d8da8e1b9aafaf6235e562d83802a1b7215e7fb414f6b02755e6"
    ):
        return ["BLS completion candidate digest mismatch"]
    if (
        hashlib.sha256(deps.encode()).hexdigest()
        != "1a69a6c6c4e385b45c127e705b4e94979cafd901c47f7b0dc88d162f15b764ec"
    ):
        return ["BLS completion dependencies digest mismatch"]
    statements = [item["stmt"] for item in json.loads(parse_sql_json(sql))["stmts"]]
    if [next(iter(stmt)) for stmt in statements] != ["CreateFunctionStmt", "GrantStmt"]:
        return ["Unexpected BLS completion statement"]
    node = statements[0]["CreateFunctionStmt"]
    opts = {item["DefElem"]["defname"]: item["DefElem"].get("arg", {}) for item in node["options"]}
    errors = []
    if (
        strings(node["funcname"]) != ["bls_fixture", "finish_due_v1"]
        or opts["language"]["String"]["sval"] != "plpgsql"
        or opts["volatility"]["String"]["sval"] != "volatile"
        or opts.get("security", {}).get("Boolean", {}).get("boolval", False)
        or node.get("replace", False)
        or statements[1]["GrantStmt"].get("is_grant", False)
    ):
        errors.append("Unexpected BLS completion function or ACL")
    measures = inspect_function(sql)
    if measures["nesting"] > 3 or measures["dynamic_statements"]:
        errors.append("BLS completion nesting or dynamic SQL rejected")
    body = strings(opts["as"]["List"]["items"])[0]
    if sum(bool(line.strip()) for line in body.splitlines()) > 150:
        errors.append("BLS completion exceeds orchestration LOC budget")
    if any(key == "CreateExtensionStmt" for key, _ in walk(json.loads(parse_sql_json(deps)))):
        errors.append("BLS completion fixture must not enable network extensions")
    return errors


def validate():
    return validate_parser() + validate_completion()
