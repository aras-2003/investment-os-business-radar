"""Narrow exact-artifact admission of the internal one-use claim transition."""

import hashlib

PROFILE = "control_claim_v1"
IDENTITY = "investment_os_internal.br_control_claim_execution_v1"
PATH = "business-radar/control-plane/orchestration/claim_execution_v1.sql"
SHA256 = "b597c95f622758fffa434bfe927f1176fb40f52b637e9e0a1713100a071be351"
DEPENDENCY = "C.SHARED.EXECUTION.001"


def claim_profile_valid(row):
    budget = row.get("resource_budget", {})
    return (
        row.get("test_profile") == PROFILE
        and row.get("id") == "C.SHARED.CLAIM.001"
        and row.get("layer") == "control-plane"
        and row.get("type") == "CLAIM"
        and row.get("class") == "atomic"
        and row.get("implementation") == IDENTITY
        and row.get("source") == PATH
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("depends_on") == [DEPENDENCY]
        and row.get("side_effects") == ["consume_execution_claim"]
        and isinstance(budget, dict)
        and budget
        == {
            "max_formatted_loc": 100,
            "relation_reads": 1,
            "writes": 1,
            "network_calls": 0,
        }
    )


def claim_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") == PROFILE
    }


def check_claim(sql, contract):
    from scripts.check_plpgsql import inspect_function

    if not claim_profile_valid(contract) or hashlib.sha256(sql.encode()).hexdigest() != SHA256:
        return ["Control claim artifact or scope mismatch"]
    measures = inspect_function(sql)
    if measures["nesting"] > 3 or measures["dynamic_statements"]:
        return ["Control claim procedural budget"]
    if sum(bool(line.strip()) for line in sql.splitlines()) > 100:
        return ["Control claim LOC budget"]
    return []
