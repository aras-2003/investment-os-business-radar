"""Static scope checks for reviewed, append-only canonical SQL publication.

Not a SQL sandbox or production authority. Runtime dependency parity, trusted
caller identity and transaction/row budgets remain separate release gates.
"""

import json
import re

from pglast import parse_sql
from pglast.parser import parse_plpgsql_json, parse_sql_json

from scripts.check_plpgsql import format_function, inspect_function
from scripts.check_pure_plpgsql import (
    builtin_type,
    function_body,
    normalize_tokens,
    options,
    tokens,
)
from scripts.check_sql import strings, walk

READS = {
    "public.market_indicators",
    "public.market_source_candidates",
    "public.market_observations",
    "public.decision_radar_source_occurrences",
    "public.decision_radar_ingestion_receipts",
}
INSERTS = {"public.market_observations", "public.decision_radar_ingestion_receipts"}
DEPENDENCIES = {
    "public.decision_radar_occurrence_queue_v1",
    "public.decision_radar_global_input_valid_v1",
    "radar_runtime.require_dol_capture_v1",
}
BUILTINS = {
    "array_append",
    "array_position",
    "cardinality",
    "clock_timestamp",
    "extract",
    "hashtextextended",
    "jsonb_array_elements",
    "jsonb_array_length",
    "jsonb_build_array",
    "jsonb_build_object",
    "jsonb_typeof",
    "pg_advisory_xact_lock",
    "timezone",
    "trunc",
    "unnest",
    "upper",
}
DISALLOWED = {
    "ALTER",
    "CALL",
    "COMMIT",
    "COPY",
    "CREATE",
    "DELETE",
    "DO",
    "DROP",
    "EXECUTE",
    "GRANT",
    "IMPORT",
    "LISTEN",
    "LOCK",
    "MERGE",
    "NOTIFY",
    "OPERATOR",
    "RESET",
    "REVOKE",
    "ROLLBACK",
    "SET",
    "TRUNCATE",
    "UNLISTEN",
    "UPDATE",
    "VACUUM",
}


def relation(node):
    return node.get("schemaname", "") + "." + node.get("relname", "")


def check_sql_tree(tree):
    errors = []
    for statement in tree["stmts"]:
        if set(statement["stmt"]) not in ({"SelectStmt"}, {"InsertStmt"}):
            errors.append("Unexpected publication statement")
    for kind, node in walk(tree):
        if kind == "RangeVar" and relation(node) not in READS:
            errors.append("Unapproved publication relation")
        if kind == "InsertStmt" and (
            relation(node["relation"]) not in INSERTS
            or node.get("onConflictClause")
            or node.get("withClause")
            or len(node.get("selectStmt", {}).get("SelectStmt", {}).get("valuesLists", [])) != 1
        ):
            errors.append("Unapproved insert target or conflict action")
        if kind in {"UpdateStmt", "DeleteStmt", "MergeStmt", "IntoClause", "SQLValueFunction"}:
            errors.append("Unexpected mutation or implicit session value")
        if kind == "FuncCall":
            names = strings(node.get("funcname", []))
            if not names or not (
                ".".join(names) in DEPENDENCIES
                or (names[:-1] in ([], ["pg_catalog"]) and names[-1] in BUILTINS)
            ):
                errors.append("Unapproved publication callable")
        if kind == "A_Expr" and len(node.get("name", [])) > 1:
            errors.append("Qualified operator rejected")
        if kind == "TypeName":
            names = strings(node.get("names", []))
            if names not in (
                ["pg_catalog", "time"],
                ["time"],
                ["pg_catalog", "timestamptz"],
                ["timestamptz"],
                ["uuid"],
                ["pg_catalog", "uuid"],
            ):
                builtin_type(node)
    return errors


def embedded_errors(sql):
    errors = []
    for key, node in walk(json.loads(parse_plpgsql_json(sql))):
        if key in {
            "PLpgSQL_stmt_dynexecute",
            "PLpgSQL_stmt_dynfors",
            "PLpgSQL_stmt_loop",
            "PLpgSQL_stmt_while",
            "PLpgSQL_stmt_fori",
            "PLpgSQL_stmt_foreach_a",
            "PLpgSQL_stmt_open",
            "PLpgSQL_stmt_fetch",
            "PLpgSQL_stmt_call",
        }:
            errors.append("Unbounded or dynamic procedural construct")
        if key != "PLpgSQL_expr":
            continue
        query = node["query"]
        mode = node.get("parseMode", 0)
        if mode in (3, 4, 5):
            match = re.match(r"^.*?(?::=|=)\s*(.+)$", query, flags=re.DOTALL)
            if not match:
                raise ValueError("Unsupported publication assignment")
            query, mode = match[1], 2
        if mode == 2:
            query = "SELECT " + query
        elif mode != 0:
            raise ValueError("Unsupported publication expression mode")
        errors.extend(check_sql_tree(json.loads(parse_sql_json(query))))
    return sorted(set(errors))


def check_function(sql, contract):
    """Require one exact create-only invoker and exact full client-role revoke."""
    statements = [item["stmt"] for item in json.loads(parse_sql_json(sql))["stmts"]]
    if [next(iter(stmt)) for stmt in statements] != ["CreateFunctionStmt", "GrantStmt"]:
        return ["Expected publication function and revoke"]
    node = statements[0]["CreateFunctionStmt"]
    opts = options(node)
    names = strings(node["funcname"])
    identity = ".".join(names)
    parsed = parse_sql(sql)
    definition = parsed[0].stmt
    settings = [opt.arg for opt in definition.options if opt.defname == "set"]
    expected = parse_sql("SET search_path = '';")[0].stmt
    if (
        identity != contract["implementation"]
        or not re.fullmatch(r"investment_os_internal\.[a-z_][a-z0-9_]*", identity)
        or node.get("replace", False)
        or opts.get("language", {}).get("String", {}).get("sval") != "plpgsql"
        or opts.get("volatility", {}).get("String", {}).get("sval") != "volatile"
        or opts.get("security", {}).get("Boolean", {}).get("boolval", False)
        or settings != [expected]
        or len(opts) != len(definition.options)
        or set(opts) - {"as", "language", "security", "set", "volatility"}
    ):
        return ["Unexpected publication definition or security"]
    parameters = [item["FunctionParameter"] for item in node.get("parameters", [])]
    if any(
        p.get("defexpr") or p.get("mode") not in (None, "FUNC_PARAM_DEFAULT", "FUNC_PARAM_IN")
        for p in parameters
    ):
        return ["Unexpected publication parameter"]
    signature = ", ".join(builtin_type(p["argType"]) for p in parameters)
    builtin_type(node["returnType"])
    acl = parse_sql(
        f"REVOKE ALL ON FUNCTION {identity}({signature}) "
        "FROM PUBLIC, anon, authenticated, service_role;"
    )[0].stmt
    errors = []
    if parsed[1].stmt != acl:
        errors.append("Publication ACL mismatch")
    body = function_body(opts)
    words = tokens(body)
    if any(word.upper() in DISALLOWED or word.startswith(('"', 'U&"')) for word in words):
        errors.append("Disallowed publication token")
    errors.extend(embedded_errors(sql))
    measurements = inspect_function(sql)
    formatted = format_function(sql)
    formatted_node = json.loads(parse_sql_json(formatted))["stmts"][0]["stmt"]["CreateFunctionStmt"]
    formatted_body = function_body(options(formatted_node))
    limit = contract["resource_budget"]["max_formatted_loc"]
    if (
        measurements["nesting"] > 3
        or measurements["dynamic_statements"]
        or inspect_function(formatted) != measurements
        or normalize_tokens(body) != normalize_tokens(formatted_body)
        or sum(bool(line.strip()) for line in formatted_body.splitlines()) > limit
    ):
        errors.append("Publication structural or formatting limit")
    return sorted(set(errors))
