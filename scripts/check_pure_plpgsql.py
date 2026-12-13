"""Conservative static gate for registered, no-I/O PL/pgSQL functions."""

import json
import re

from pglast import parse_sql
from pglast.parser import parse_plpgsql_json, parse_sql_json, scan

from scripts.check_plpgsql import format_function, inspect_function
from scripts.check_sql import strings, walk

# Source-independent pure builtins, plus bounded SQL expression syntax.
CALLS = {
    "ABS",
    "AND",
    "ARRAY",
    "BTRIM",
    "CASE",
    "CEIL",
    "CHAR_LENGTH",
    "COALESCE",
    "EXTRACT",
    "FLOOR",
    "GREATEST",
    "IF",
    "IN",
    "JSONB_BUILD_ARRAY",
    "JSONB_BUILD_OBJECT",
    "LEAST",
    "LENGTH",
    "LOWER",
    "MAKE_DATE",
    "NULLIF",
    "NUMERIC",
    "NOT",
    "OR",
    "REGEXP_MATCH",
    "REPLACE",
    "RETURN",
    "ROUND",
    "SELECT",
    "SUBSTRING",
    "UPPER",
    "XMLPARSE",
    "XMLTABLE",
    "XML_IS_WELL_FORMED_DOCUMENT",
}
FORBIDDEN = {
    "ALTER",
    "ANALYZE",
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
    "INSERT",
    "JOIN",
    "LISTEN",
    "LOCK",
    "MERGE",
    "NOTIFY",
    "OPERATOR",
    "PERFORM",
    "REINDEX",
    "RESET",
    "REVOKE",
    "ROLLBACK",
    "SET",
    "TABLE",
    "TRUNCATE",
    "UNLISTEN",
    "UPDATE",
    "VACUUM",
    "WITH",
}
CAST_TYPES = {"BIGINT", "BOOLEAN", "DATE", "INTEGER", "JSONB", "NUMERIC", "TEXT", "XML"}
DATE_PARTS = {"DAY", "EPOCH", "ISODOW", "MONTH", "YEAR"}


def tokens(text):
    return [text[item.start : item.end + 1] for item in scan(text)]


def normalize_tokens(body):
    return [token.lower() if token.isidentifier() else token for token in tokens(body)]


def check_tokens(body):
    words = [token.upper() for token in tokens(body)]
    errors = []
    for i, word in enumerate(words):
        prev = words[i - 1] if i else ""
        following = words[i + 1] if i + 1 < len(words) else ""
        if word in FORBIDDEN or word.startswith(('"', 'U&"')):
            errors.append("Forbidden procedural token")
        if word == "RAISE" and following != "EXCEPTION":
            errors.append("Only explicit failure exceptions are allowed")
        if word == "FROM" and following != "XMLTABLE" and prev not in DATE_PARTS:
            errors.append("Relation access is outside pure profile")
        if prev == "::" and word not in CAST_TYPES:
            errors.append("Unqualified cast target")
        if following == "(" and (word.isidentifier() or word.startswith('"')):
            if word not in CALLS or prev == ".":
                errors.append("Unqualified callable or expression")
    return sorted(set(errors))


def builtin_type(node, extended=False):
    names = strings(node.get("names", []))
    allowed = CAST_TYPES | {"INT4", "INT8", "BOOL"}
    if extended:
        allowed |= {"UUID", "TIMESTAMPTZ", "TIMESTAMP", "BYTEA"}
    if (
        len(names) not in (1, 2)
        or (len(names) == 2 and names[0] != "pg_catalog")
        or names[-1].upper() not in allowed
        or node.get("pct_type")
        or node.get("setof")
        or node.get("typmods")
    ):
        raise ValueError("Unqualified pure profile type")
    return ".".join(names) + "[]" * len(node.get("arrayBounds", []))


def check_expressions(sql):
    """Parse embedded SQL independently; do not rely on keyword scanning alone."""
    errors = []
    for key, expression in walk(json.loads(parse_plpgsql_json(sql))):
        if key != "PLpgSQL_expr":
            continue
        query = expression["query"]
        mode = expression.get("parseMode", 0)
        if mode in (3, 4, 5):
            match = re.match(r"^.*?(?::=|=)\s*(.+)$", query, flags=re.DOTALL)
            if not match:
                raise ValueError("Unsupported procedural assignment")
            query, mode = match[1], 2
        if mode == 2:
            query = "SELECT " + query
        elif mode != 0:
            raise ValueError("Unsupported procedural expression mode")
        tree = json.loads(parse_sql_json(query))
        for statement in tree["stmts"]:
            if set(statement["stmt"]) != {"SelectStmt"}:
                errors.append("Embedded statement is not a pure SELECT")
        for kind, node in walk(tree):
            if kind in {"RangeVar", "IntoClause", "SQLValueFunction"}:
                errors.append("Relation, write or implicit session value in pure procedure")
            if kind == "FuncCall":
                names = strings(node.get("funcname", []))
                prefix_ok = names[:-1] in ([], ["pg_catalog"])
                if not names or names[-1].upper() not in CALLS or not prefix_ok:
                    errors.append("Unqualified embedded callable")
            if kind == "TypeName":
                builtin_type(node)
            if kind == "A_Expr" and len(node.get("name", [])) > 1:
                errors.append("Qualified operator in pure procedure")
    return sorted(set(errors))


def options(node):
    return {item["DefElem"]["defname"]: item["DefElem"].get("arg", {}) for item in node["options"]}


def function_body(opts):
    return opts["as"]["List"]["items"][0]["String"]["sval"]


def check_function(sql, contract):
    """Check exact function DDL, token-preserving format and bounded procedure."""
    from scripts.check_pure_jsonb_batch import PROFILE, check_batch_expressions

    batch = contract.get("test_profile") == PROFILE
    ast = json.loads(parse_sql_json(sql))
    statements = [item["stmt"] for item in ast["stmts"]]
    if [next(iter(stmt)) for stmt in statements] != ["CreateFunctionStmt", "GrantStmt"]:
        return ["Pure PL/pgSQL requires one function and its ACL revoke"]
    node = statements[0]["CreateFunctionStmt"]
    revoke = statements[1]["GrantStmt"]
    opts = options(node)
    names = [item["String"]["sval"] for item in node["funcname"]]
    body = function_body(opts)
    errors = []
    if (
        ".".join(names) != contract["implementation"]
        or names[0] != "investment_os_internal"
        or node.get("replace", False)
        or opts.get("language", {}).get("String", {}).get("sval") != "plpgsql"
        or opts.get("volatility", {}).get("String", {}).get("sval") != "immutable"
        or opts.get("security", {}).get("Boolean", {}).get("boolval", False)
        or revoke.get("is_grant", False)
    ):
        errors.append("Unexpected pure PL/pgSQL DDL or security")
    if errors:
        return errors
    # Compare parsed AST nodes, not a string or a permissive ACL flag.
    parsed = parse_sql(sql)
    definition = parsed[0].stmt
    settings = [opt.arg for opt in definition.options if opt.defname == "set"]
    expected = parse_sql("SET search_path = '';")[0].stmt
    allowed_options = {"as", "language", "security", "set", "volatility"}
    if (
        settings != [expected]
        or len(opts) != len(definition.options)
        or set(opts) - allowed_options
    ):
        errors.append("Unexpected function options or nonempty search path")
    if not re.fullmatch(r"investment_os_internal\.[a-z_][a-z0-9_]*", ".".join(names)):
        return errors + ["Invalid pure function identity"]
    parameters = [item["FunctionParameter"] for item in node.get("parameters", [])]
    if any(
        p.get("defexpr") or p.get("mode") not in (None, "FUNC_PARAM_DEFAULT", "FUNC_PARAM_IN")
        for p in parameters
    ):
        return errors + ["Only simple input parameters are supported"]
    signature = ", ".join(builtin_type(p["argType"], extended=batch) for p in parameters)
    builtin_type(node["returnType"], extended=batch)
    roles = "PUBLIC, anon, authenticated, service_role" if batch else "PUBLIC, anon, authenticated"
    expected_acl = parse_sql(
        f"REVOKE ALL ON FUNCTION {'.'.join(names)}({signature}) FROM {roles};"
    )[0].stmt
    if parsed[1].stmt != expected_acl:
        errors.append("ACL revoke must match exact function signature and roles")
    if batch:
        words = [token.upper() for token in tokens(body)]
        if any(
            word in (FORBIDDEN - {"JOIN", "WITH"}) or word.startswith(('"', 'U&"'))
            for word in words
        ):
            errors.append("Forbidden batch token")
        if any(
            word == "RAISE" and words[i + 1] != "EXCEPTION" for i, word in enumerate(words[:-1])
        ):
            errors.append("Only explicit failure exceptions are allowed")
        errors.extend(check_batch_expressions(sql, set(contract["dependency_calls"].values())))
    else:
        errors.extend(check_tokens(body))
        errors.extend(check_expressions(sql))
    measures = inspect_function(sql)
    if measures["nesting"] > 3 or measures["dynamic_statements"]:
        errors.append("Procedural complexity or dynamic SQL rejected")
    formatted = format_function(sql)
    formatted_node = json.loads(parse_sql_json(formatted))["stmts"][0]["stmt"]["CreateFunctionStmt"]
    formatted_body = function_body(options(formatted_node))
    if inspect_function(formatted) != measures or normalize_tokens(body) != normalize_tokens(
        formatted_body
    ):
        errors.append("Formatter changed procedural tokens")
    limit = contract["resource_budget"]["max_formatted_loc"]
    if sum(bool(line.strip()) for line in formatted_body.splitlines()) > limit:
        errors.append("Formatted LOC exceeds declared process budget")
    return errors
