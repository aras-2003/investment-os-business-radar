"""Exact optional EODHD bridge qualification; not deployment authorization."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = "infrastructure/security/eodhd_claim_bridge_v1.sql"
FIXTURE = "tests/fixtures/p01_eodhd_claim_bridge_parity.sql"
ROLLBACK = "tests/fixtures/p01_eodhd_claim_bridge_rollback.sql"
ARTIFACTS = {
    BRIDGE: "c73446bde981f6dc727966219e1d868c2f4aee443020f5d158e0cd843dcf2e40",
    FIXTURE: "f35bb96b6c88564a8883a7e873848bf1c0fed9a67a37ae2ed1dfd0356561c590",
    ROLLBACK: "835505736c6697020d7080699333961738e218cd0934739de9129a6690baa194",
}

PLAN = "infrastructure/security/eodhd_claim_plan_v2.sql"
PLAN_FIXTURE = "tests/fixtures/p01_eodhd_claim_plan_parity.sql"
PLAN_ROLLBACK = "tests/fixtures/p01_eodhd_claim_plan_rollback.sql"
PLAN_DEPS = "tests/fixtures/p01_eodhd_claim_plan_dependencies.sql"
PLAN_ARTIFACTS = {
    PLAN: "2717fe680a94f7fd39aa0f0485b1fc0b33a91e3b14b7e489a17a4eca3953b0a5",
    PLAN_FIXTURE: "014a34e4c7d26a68db0a98a4392a1ad1f47d4bdf8bbb3a52d65603d01256535f",
    PLAN_ROLLBACK: "71b5e8ebd1e93021a15a97c95db4b6da7bf8fe1a153b8b30b9ff5e027a0fb840",
    PLAN_DEPS: "908c0b0de9a0669e204235dde8e3efcdd66afc50c729066ee357455b2d0503ab",
}
EXACT_PATHS = ARTIFACTS.keys() | PLAN_ARTIFACTS.keys()


def read_exact_bundle(tracked, artifacts, root):
    present = set(tracked) & artifacts.keys()
    if not present:
        return {}
    if present != artifacts.keys():
        raise ValueError("Incomplete EODHD bridge closure")
    result = {}
    for name, digest in artifacts.items():
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing or linked EODHD bridge artifact")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("EODHD bridge digest mismatch")
        result[name] = raw
    return result


def read_bundle(tracked, root=ROOT):
    return read_exact_bundle(tracked, ARTIFACTS, root)


def read_plan_bundle(tracked, root=ROOT):
    bundle = read_exact_bundle(tracked, PLAN_ARTIFACTS, root)
    if bundle and not read_bundle(tracked, root):
        raise ValueError("EODHD plan requires exact bridge predecessor")
    return bundle


def validate_plan(tracked):
    from pglast.parser import parse_sql_json

    from scripts.check_plpgsql import inspect_function

    try:
        bundle = read_plan_bundle(tracked)
        if not bundle:
            return []
        for name in (PLAN, PLAN_ROLLBACK):
            sql = bundle[name].decode()
            statements = [row["stmt"] for row in json.loads(parse_sql_json(sql))["stmts"]]
            if [next(iter(row)) for row in statements] != ["CreateFunctionStmt", "GrantStmt"]:
                return ["EODHD plan replacement scope"]
            node = statements[0]["CreateFunctionStmt"]
            function = [item["String"]["sval"] for item in node["funcname"]]
            if function != ["investment_os_internal", "br_eodhd_claim_and_reserve_v1"]:
                return ["EODHD plan predecessor mismatch"]
            if not node.get("replace") or statements[1]["GrantStmt"].get("is_grant"):
                return ["EODHD plan replacement or privilege scope"]
            measures = inspect_function(sql)
            if measures["nesting"] > 3 or measures["dynamic_statements"]:
                return ["EODHD plan procedural budget"]
            if sum(bool(line.strip()) for line in sql.splitlines()) > 150:
                return ["EODHD plan LOC budget"]
        for name in (PLAN_FIXTURE, PLAN_DEPS):
            parse_sql_json(bundle[name].decode())
    except Exception:
        return ["EODHD exact plan successor qualification failed"]
    print("PASS: EODHD exact plan successor, predecessor rollback and no new grants")
    return []


def validate(tracked):
    from pglast.parser import parse_sql_json

    from scripts.check_plpgsql import inspect_function

    try:
        bundle = read_bundle(tracked)
        if not bundle:
            return validate_plan(tracked)
        sql = bundle[BRIDGE].decode()
        statements = json.loads(parse_sql_json(sql))["stmts"]
        shapes = [next(iter(row["stmt"])) for row in statements]
        if shapes != ["CreateFunctionStmt", "GrantStmt", "CreateFunctionStmt"] + ["GrantStmt"] * 3:
            return ["EODHD bridge statement shape mismatch"]
        measures = inspect_function(sql)
        if measures["nesting"] > 3 or measures["dynamic_statements"]:
            return ["EODHD bridge procedural budget"]
        if sum(bool(line.strip()) for line in sql.splitlines()) > 100:
            return ["EODHD bridge LOC budget"]
        for name in (FIXTURE, ROLLBACK):
            parse_sql_json(bundle[name].decode())
    except Exception:
        return ["EODHD bridge exact closure qualification failed"]
    print("PASS: EODHD exact two-function bridge and rollback closure")
    return validate_plan(tracked)
