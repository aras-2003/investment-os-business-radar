"""Exact research reader admission; no general-purpose view or DDL permission."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = "business-radar/silver/macroeconomics/bls/history_research_v1.sql"
SHA256 = "260ba82700781fd6636d6e40b2f3c683412ad254c6bfae3d527568c13778409a"


def validate_identity():
    path = ROOT / PATH
    if not path.is_file() or path.is_symlink():
        return ["Missing exact BLS Silver artifact"]
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        return ["BLS Silver exact artifact mismatch"]
    return []


def validate():
    from pglast.parser import parse_sql_json

    errors = validate_identity()
    if errors:
        return errors
    template = (ROOT / PATH).read_text()
    if template.count("__HASHES__") != 1:
        return ["BLS Silver placeholder scope"]
    parsed = json.loads(parse_sql_json(template.replace("__HASHES__", "'synthetic'")))
    stmts = [list(row["stmt"]) for row in parsed["stmts"]]
    if stmts != [["ViewStmt"], ["GrantStmt"]]:
        return ["BLS Silver statement scope"]
    print("PASS: exact scoped BLS Silver view and revoke only")
    return []


def profile_valid(row):
    return (
        row.get("test_profile") == "bls_research_view_v1"
        and row.get("id") == "S.BLS.HISTORY.001"
        and row.get("layer") == "silver"
        and row.get("type") == "RESEARCH_VIEW"
        and row.get("class") == "domain"
        and row.get("source") == PATH
        and row.get("implementation") == "investment_os_internal.br_bls_history_silver_v1"
        and row.get("depends_on") == ["B.SHARED.CAPTURE.001"]
        and row.get("side_effects") == []
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("resource_budget")
        == {"max_formatted_loc": 200, "relation_reads": 3, "writes": 0, "network_calls": 0}
        and row.get("test") == "tests/fixtures/bls_silver_research_parity.sql"
    )
