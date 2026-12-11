"""Reconcile private inventory and contract IDs without logging identifiers or values.

This validates declared contract completeness, not formula correctness or executed tests.
Run only in an authorized private environment for production data.
"""

import argparse
import json
from pathlib import Path

FIELDS = {
    "id",
    "layer",
    "kind",
    "version",
    "purpose",
    "algorithm",
    "inputs",
    "output",
    "unit",
    "period",
    "scope",
    "freshness_rule",
    "qualification_rule",
    "missing_rule",
    "point_in_time_rule",
    "lineage_rule",
    "implementation_ref",
    "tests",
}
CHECKS = {"positive", "negative", "missing", "pit", "lineage", "replay"}


def reconcile(inventory, contracts):
    """Return counts only; never expose metric names or contract contents."""
    ids = inventory.get("indicator_codes")
    rows = contracts.get("metrics")
    if not isinstance(ids, list) or not isinstance(rows, list):
        return {"invalid_structure": 1}
    valid_ids = [x for x in ids if isinstance(x, str) and x.strip()]
    valid_rows = [
        r for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str) and r["id"].strip()
    ]
    expected = set(valid_ids)
    actual = {r["id"] for r in valid_rows}
    incomplete = 0
    for row in valid_rows:
        if not FIELDS <= row.keys():
            incomplete += 1
            continue
        required_strings = FIELDS - {"inputs", "tests"}
        if (
            any(not isinstance(row[k], str) or not row[k].strip() for k in required_strings)
            or row["layer"] not in {"bronze", "silver", "gold"}
            or row["kind"] not in {"observation", "calculation", "aggregation", "classification"}
            or not isinstance(row["inputs"], list)
            or not row["inputs"]
            or not all(isinstance(v, str) and v.strip() for v in row["inputs"])
            or not isinstance(row["tests"], dict)
            or not CHECKS <= row["tests"].keys()
            or any(
                not isinstance(row["tests"][k], str) or not row["tests"][k].strip() for k in CHECKS
            )
        ):
            incomplete += 1
    return {
        "inventory": len(expected),
        "contracts": len(actual),
        "missing_contracts": len(expected - actual),
        "unknown_contracts": len(actual - expected),
        "duplicate_inventory_ids": len(valid_ids) - len(expected),
        "duplicate_contract_ids": len(valid_rows) - len(actual),
        "malformed_records": len(ids) - len(valid_ids) + len(rows) - len(valid_rows),
        "incomplete_contracts": incomplete,
        "empty_inventory": int(not expected),
    }


def is_complete(report):
    return not any(value for key, value in report.items() if key not in {"inventory", "contracts"})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--contracts", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = reconcile(
            json.loads(args.inventory.read_text()), json.loads(args.contracts.read_text())
        )
    except (OSError, ValueError, AttributeError, TypeError):
        print("FAIL: invalid or missing private inventory/contract file")
        return 1
    print(json.dumps(report, sort_keys=True))
    print("UNVERIFIED: actual algorithm results and executed test evidence")
    return int(not is_complete(report))


if __name__ == "__main__":
    raise SystemExit(main())
