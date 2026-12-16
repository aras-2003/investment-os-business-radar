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


def read_bundle(tracked, root=ROOT):
    present = set(tracked) & ARTIFACTS.keys()
    if not present:
        return {}
    if present != ARTIFACTS.keys():
        raise ValueError("Incomplete EODHD bridge closure")
    result = {}
    for name, digest in ARTIFACTS.items():
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing or linked EODHD bridge artifact")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("EODHD bridge digest mismatch")
        result[name] = raw
    return result


def validate(tracked):
    from pglast.parser import parse_sql_json

    from scripts.check_plpgsql import inspect_function

    try:
        bundle = read_bundle(tracked)
        if not bundle:
            return []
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
    return []
