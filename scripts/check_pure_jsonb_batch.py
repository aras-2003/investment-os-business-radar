"""Static qualification for bounded, pure JSONB batch computations.

The legacy pure_plpgsql_v1 profile is unchanged. This profile admits only
local JSONB rows, lexically scoped nonrecursive CTEs and declared immutable
dependencies. Static analysis does not prove runtime input bounds or semantics.
"""

import json
import re

from pglast.parser import parse_plpgsql_json, parse_sql_json

from scripts.check_sql import strings, walk

PROFILE = "pure_jsonb_batch_v1"
CALLS = {
    "count",
    "jsonb_agg",
    "jsonb_build_array",
    "jsonb_build_object",
    "jsonb_typeof",
    "jsonb_array_length",
    "jsonb_array_elements",
    "octet_length",
    "char_length",
    "encode",
    "sha256",
    "convert_to",
    "isfinite",
    "substring",
    "regexp_replace",
    "split_part",
    "timezone",
    "coalesce",
}
STATEMENTS = {
    "PLpgSQL_stmt_block",
    "PLpgSQL_stmt_if",
    "PLpgSQL_stmt_raise",
    "PLpgSQL_stmt_assign",
    "PLpgSQL_stmt_execsql",
    "PLpgSQL_stmt_return",
}
REJECT_NODES = {
    "IntoClause",
    "SQLValueFunction",
    "LockingClause",
    "RangeTableSample",
    "TableFunc",
    "RangeTableFunc",
    "CollateClause",
    "RangeSubselect",
}


def expression_sql(expression):
    query = expression["query"]
    mode = expression.get("parseMode", 0)
    if mode in (3, 4, 5):
        match = re.match(r"^.*?(?::=|=)\s*(.+)$", query, flags=re.DOTALL)
        if not match:
            raise ValueError("Unsupported batch assignment")
        query, mode = match[1], 2
    if mode == 2:
        return "SELECT " + query
    if mode != 0:
        raise ValueError("Unsupported batch expression mode")
    return query


def inspect_query(value, visible, dependencies, errors):
    """Check each SELECT and CTE in its own lexical scope, not a global name list."""
    from scripts.check_pure_plpgsql import builtin_type

    if isinstance(value, list):
        for child in value:
            inspect_query(child, visible, dependencies, errors)
        return
    if not isinstance(value, dict):
        return
    # Protobuf JSON encodes some embedded AST nodes as unwrapped fields.
    # Normalize only in their known typed context; never infer relation scope.
    for kind, node in value.items():
        if kind == "SelectStmt":
            local = set(visible)
            raw_clause = node.get("withClause", {})
            clause = raw_clause.get("WithClause", raw_clause)
            if clause.get("recursive"):
                errors.add("Recursive CTE rejected")
            if node.get("intoClause") or node.get("lockingClause"):
                errors.add("Write or row lock in batch")
            for wrapped in clause.get("ctes", []):
                cte = wrapped.get("CommonTableExpr", wrapped)
                name = cte["ctename"]
                query = cte["ctequery"]
                if set(query) != {"SelectStmt"} or name in local:
                    errors.add("Invalid or shadowed CTE")
                inspect_query(query, local, dependencies, errors)
                local.add(name)
            for key, child in node.items():
                if key != "withClause":
                    inspect_query(child, local, dependencies, errors)
            continue
        if kind == "RangeVar" and (
            node.get("schemaname") or node.get("catalogname") or node.get("relname") not in visible
        ):
            errors.add("External relation rejected")
        if kind in REJECT_NODES:
            errors.add("Unsupported batch SQL node")
        if kind == "FuncCall":
            names = strings(node.get("funcname", []))
            if not names or not (
                (names[:-1] in ([], ["pg_catalog"]) and names[-1].lower() in CALLS)
                or ".".join(names) in dependencies
            ):
                errors.add("Unqualified batch callable")
        if kind == "RangeFunction":
            for key, call in walk(node.get("functions", [])):
                if key == "FuncCall":
                    names = strings(call.get("funcname", []))
                    if names[-1:] != ["jsonb_array_elements"]:
                        errors.add("Unqualified set-returning callable")
        if kind == "TypeName":
            builtin_type(node, extended=True)
        if kind == "A_Expr" and len(node.get("name", [])) > 1:
            errors.add("Qualified operator rejected")
        inspect_query(node, visible, dependencies, errors)


def check_batch_expressions(sql, dependencies):
    errors = set()
    tree = json.loads(parse_plpgsql_json(sql))
    for key, node in walk(tree):
        if key.startswith("PLpgSQL_stmt_") and key not in STATEMENTS:
            errors.add("Unqualified batch procedural statement")
        if key != "PLpgSQL_expr":
            continue
        parsed = json.loads(parse_sql_json(expression_sql(node)))
        for statement in parsed["stmts"]:
            if set(statement["stmt"]) != {"SelectStmt"}:
                errors.add("Non-SELECT batch statement")
            inspect_query(statement["stmt"], set(), dependencies, errors)
    return sorted(errors)
