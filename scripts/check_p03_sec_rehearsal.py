"""Exact, non-deployable SEC rehearsal gate; no runtime or migration admission."""

import hashlib
import json
from pathlib import Path

from pglast.parser import parse_sql_json

from scripts.check_plpgsql import format_function, inspect_function
from scripts.check_sql import strings, walk

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "tests/fixtures/"
SCHEMA = "p03_pkg_rehearsal"
FINALIZER = PREFIX + "p03_sec_finalizer_rehearsal.sql"
GUARDS = PREFIX + "p03_shared_lineage_guards_rehearsal.sql"
# Exact Git blob identities of the reviewed evidence candidate, not runtime authority.
FIXTURES = {
    FINALIZER: "cbb8a296a2bd0d489760a74a780aef941b2a82ac",
    GUARDS: "fc707afc9ebd60549a45d0d548328cdd0c516b4d",
}
FUNCTIONS = {
    FINALIZER: ["sec_fail", "sec_finalize"],
    GUARDS: ["sec_guard_execution", "sec_guard_capture", "sec_guard_event"],
}
TRIGGERS = {
    "sec_execution_guard": ("br_control_execution_v1", "sec_guard_execution"),
    "sec_capture_guard": ("br_bronze_capture_v1", "sec_guard_capture"),
    "sec_event_guard": ("br_bronze_retrieval_event_v1", "sec_guard_event"),
}


def blob_id(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def validate_fixture(path, raw):
    if path not in FIXTURES or blob_id(raw) != FIXTURES[path]:
        return ["SEC rehearsal fixture identity mismatch"]
    return inspect_fixture(path, raw)


def inspect_fixture(path, raw):
    errors = []
    try:
        sql = raw.decode()
        items = json.loads(parse_sql_json(sql))["stmts"]
        expected = ["CreateFunctionStmt"] * len(FUNCTIONS[path]) + ["GrantStmt"]
        if path == GUARDS:
            expected += ["CreateTrigStmt"] * len(TRIGGERS)
        if [next(iter(item["stmt"])) for item in items] != expected:
            return ["SEC rehearsal statement scope mismatch"]
        if any(len(line) > 120 or "\t" in line for line in sql.splitlines()):
            errors.append("SEC rehearsal readability violation")
        for idx, item in enumerate(items[: len(FUNCTIONS[path])]):
            node = item["stmt"]["CreateFunctionStmt"]
            opts = {
                option["DefElem"]["defname"]: option["DefElem"].get("arg", {})
                for option in node["options"]
            }
            if (
                strings(node["funcname"]) != [SCHEMA, FUNCTIONS[path][idx]]
                or node.get("replace", False)
                or opts.get("language", {}).get("String", {}).get("sval") != "plpgsql"
                or opts.get("security", {}).get("Boolean", {}).get("boolval", False)
            ):
                errors.append("SEC rehearsal function identity or security mismatch")
            start = item.get("stmt_location", 0)
            end = start + item["stmt_len"] if item.get("stmt_len") else len(raw)
            statement = raw[start:end].decode()
            measures = inspect_function(statement)
            if inspect_function(format_function(statement)) != measures:
                errors.append("SEC rehearsal formatter changed procedural structure")
            if measures["nesting"] > 3 or measures["dynamic_statements"]:
                errors.append("SEC rehearsal procedural bounds violated")
            body = strings(opts["as"]["List"]["items"])[0]
            if sum(bool(line.strip()) for line in body.splitlines()) > 150:
                errors.append("SEC rehearsal function LOC exceeded")
            if "search_path" not in statement.lower():
                errors.append("SEC rehearsal missing explicit search path")
        revoke = items[len(FUNCTIONS[path])]["stmt"]["GrantStmt"]
        if revoke.get("is_grant", False):
            errors.append("SEC rehearsal cannot grant privileges")
        for item in items[len(FUNCTIONS[path]) + 1 :]:
            node = item["stmt"]["CreateTrigStmt"]
            table, function = TRIGGERS[node["trigname"]]
            relation = node["relation"]
            if (
                relation.get("schemaname") != SCHEMA
                or relation.get("relname") != table
                or strings(node["funcname"]) != [SCHEMA, function]
            ):
                errors.append("SEC rehearsal trigger scope mismatch")
        if any(key == "CreateExtensionStmt" for key, _ in walk(items)):
            errors.append("SEC rehearsal cannot enable extensions")
    except Exception:
        errors.append("SEC rehearsal parser or formatter failed")
    return errors


def validate():
    errors = []
    for path in FIXTURES:
        try:
            errors.extend(validate_fixture(path, (ROOT / path).read_bytes()))
        except OSError:
            errors.append("SEC rehearsal fixture missing")
    return errors
