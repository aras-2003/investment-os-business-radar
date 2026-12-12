"""Exact research reader admission; no general-purpose view or DDL permission."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = "business-radar/gold/decision-radar/dr01/bls_history_research_v1.sql"
SHA256 = "7cff6d9e39a52aae16b6add09db57d0bbf5af28c3d1e6cab5be05143410aa262"


def validate_identity():
    path = ROOT / PATH
    if not path.is_file() or path.is_symlink():
        return ["Missing exact BLS Gold artifact"]
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        return ["BLS Gold exact artifact mismatch"]
    return []


def validate():
    from pglast.parser import parse_sql_json

    errors = validate_identity()
    if errors:
        return errors
    template = (ROOT / PATH).read_text()
    parsed = json.loads(parse_sql_json(template))
    stmts = [list(row["stmt"]) for row in parsed["stmts"]]
    if stmts != [["ViewStmt"], ["GrantStmt"]]:
        return ["BLS Gold statement scope"]
    print("PASS: exact scoped BLS Gold view and revoke only")
    return []


def profile_valid(row):
    return (
        row.get("test_profile") == "bls_gold_research_view_v1"
        and row.get("id") == "G.BLS.HISTORY.001"
        and row.get("layer") == "gold"
        and row.get("type") == "RESEARCH_VIEW"
        and row.get("class") == "domain"
        and row.get("source") == PATH
        and row.get("implementation") == "investment_os_internal.br_bls_history_gold_v1"
        and row.get("depends_on") == ["S.BLS.HISTORY.001"]
        and row.get("side_effects") == []
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("resource_budget")
        == {"max_formatted_loc": 200, "relation_reads": 3, "writes": 0, "network_calls": 0}
        and row.get("test") == "tests/fixtures/bls_gold_research_parity.sql"
    )
