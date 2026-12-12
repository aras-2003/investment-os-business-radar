"""Enforce the explicitly bounded Bronze pilot artifact and contract."""

import json
from pathlib import Path

from pglast.parser import parse_sql_json

from scripts.check_sql import strings, walk

ROOT = Path(__file__).resolve().parents[1]
PILOT = "business-radar/bronze/nbp/transport_status_v1.sql"
IDENTITY = ["investment_os_internal", "br_bronze_nbp_transport_status_v1"]


DISPATCH = "business-radar/bronze/nbp/dispatch_status_v1.sql"
DISPATCH_IDENTITY = ["investment_os_internal", "br_bronze_nbp_dispatch_status_v1"]
CAPTURE = "business-radar/bronze/nbp/capture_hash_v1.sql"
CAPTURE_IDENTITY = ["investment_os_internal", "br_bronze_nbp_capture_hash_v1"]
EVIDENCE = "business-radar/bronze/nbp/capture_evidence_v1.sql"
EVIDENCE_IDENTITY = ["investment_os_internal", "br_bronze_nbp_capture_evidence_v1"]
BLS_REQUEST = "business-radar/bronze/bls/request_body_v1.sql"
BLS_REQUEST_IDENTITY = ["investment_os_internal", "br_bronze_bls_request_body_v1"]


def validate(sql, registry, *, pilot=PILOT, identity=IDENTITY, process_id="B.NBP.TRANSPORT.001"):
    errors = []
    processes = registry.get("processes", [])
    matches = [p for p in processes if p.get("id") == process_id]
    if len(matches) != 1:
        return ["Missing unique pilot contract"]
    contract = matches[0]
    required = {
        "purpose",
        "algorithm",
        "version",
        "input_contract",
        "output_contract",
        "scope",
        "trigger",
        "lineage",
        "idempotency",
        "resource_budget",
        "test",
    }
    dependencies = ["B.NBP.CAPTURE.003"] if pilot == EVIDENCE else []
    if (
        any(not contract.get(key) for key in required)
        or contract.get("source") != pilot
        or contract.get("layer") != "bronze"
        or contract.get("class") != "atomic"
        or contract.get("depends_on") != dependencies
        or contract.get("side_effects") != []
    ):
        errors.append("Incomplete or unexpected Bronze process contract")
    parsed = json.loads(parse_sql_json(sql))
    statements = [item["stmt"] for item in parsed["stmts"]]
    if [next(iter(stmt)) for stmt in statements] != [
        "CreateSchemaStmt",
        "CreateFunctionStmt",
        "GrantStmt",
    ]:
        return errors + ["Unexpected pilot DDL scope"]
    if statements[0]["CreateSchemaStmt"].get("schemaname") != identity[0]:
        errors.append("Unexpected pilot schema")
    if statements[2]["GrantStmt"].get("is_grant", False):
        errors.append("Pilot ACL must revoke privileges, not grant them")
    function = statements[1]["CreateFunctionStmt"]
    if strings(function["funcname"]) != identity or function.get("replace", False):
        errors.append("Unexpected or replacing function identity")
    options = {
        item["DefElem"]["defname"]: item["DefElem"].get("arg", {}) for item in function["options"]
    }
    if options.get("volatility", {}).get("String", {}).get("sval") != "immutable":
        errors.append("Expected IMMUTABLE function")
    if options.get("security", {}).get("Boolean", {}).get("boolval", False):
        errors.append("Expected SECURITY INVOKER")
    body = strings(options["as"]["List"]["items"])[0]
    for key, value in walk(json.loads(parse_sql_json(body))):
        if key == "RangeVar":
            errors.append("Transport atom must not read relations")
        if key == "FuncCall":
            name = strings(value.get("funcname", []))
            if not (
                (
                    pilot == CAPTURE
                    and identity == CAPTURE_IDENTITY
                    and name == ["pg_catalog", "md5"]
                )
                or (
                    pilot == EVIDENCE and identity == EVIDENCE_IDENTITY and name == CAPTURE_IDENTITY
                )
                or (
                    pilot == BLS_REQUEST
                    and identity == BLS_REQUEST_IDENTITY
                    and name in (["pg_catalog", "jsonb_build_object"], ["pg_catalog", "extract"])
                )
            ):
                errors.append("Bronze atom must not invoke an unqualified function")
    return errors


def main():
    errors = validate(
        (ROOT / PILOT).read_text(),
        json.loads((ROOT / "architecture/processes.json").read_text()),
    )
    errors.extend(
        validate(
            (ROOT / DISPATCH).read_text(),
            json.loads((ROOT / "architecture/processes.json").read_text()),
            pilot=DISPATCH,
            identity=DISPATCH_IDENTITY,
            process_id="B.NBP.DISPATCH.002",
        )
    )
    errors.extend(
        validate(
            (ROOT / CAPTURE).read_text(),
            json.loads((ROOT / "architecture/processes.json").read_text()),
            pilot=CAPTURE,
            identity=CAPTURE_IDENTITY,
            process_id="B.NBP.CAPTURE.003",
        )
    )
    errors.extend(
        validate(
            (ROOT / EVIDENCE).read_text(),
            json.loads((ROOT / "architecture/processes.json").read_text()),
            pilot=EVIDENCE,
            identity=EVIDENCE_IDENTITY,
            process_id="B.NBP.EVIDENCE.006",
        )
    )
    errors.extend(
        validate(
            (ROOT / BLS_REQUEST).read_text(),
            json.loads((ROOT / "architecture/processes.json").read_text()),
            pilot=BLS_REQUEST,
            identity=BLS_REQUEST_IDENTITY,
            process_id="B.BLS.REQUEST.001",
        )
    )
    for error in errors:
        print("FAIL:", error)
    if not errors:
        print("PASS: bounded Bronze pilot contract and DDL scope")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
