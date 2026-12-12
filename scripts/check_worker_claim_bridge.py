"""Exact owner-approved claim bridge qualification; not activation authority."""

import hashlib
import json
from pathlib import Path

from pglast.parser import parse_sql_json

from scripts.check_plpgsql import inspect_function

ROOT = Path(__file__).resolve().parents[1]
PATH = "infrastructure/security/treasury_claim_bridge_v1.sql"
SHA256 = "aaabdcdb2714e4fd1bbbf57c21ad39227d8fd89b88f19c038f57092fcc678dbb"


def validate():
    raw = (ROOT / PATH).read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        return ["Claim bridge exact artifact mismatch"]
    sql = raw.decode()
    tree = json.loads(parse_sql_json(sql))
    nodes = [
        item["stmt"]["CreateFunctionStmt"]
        for item in tree["stmts"]
        if "CreateFunctionStmt" in item["stmt"]
    ]
    if len(nodes) != 2:
        return ["Claim bridge function count mismatch"]
    measures = inspect_function(sql)
    if measures["nesting"] > 3 or measures["dynamic_statements"]:
        return ["Claim bridge procedural budget"]
    if sum(bool(line.strip()) for line in sql.splitlines()) > 100:
        return ["Claim bridge LOC budget"]
    print("PASS: exact scoped claim bridge, two functions, bounded procedural complexity")
    return []
