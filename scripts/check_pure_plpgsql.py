"""Conservative static gate for registered, no-I/O PL/pgSQL functions."""

import json

from pglast.parser import parse_sql_json, scan

from scripts.check_plpgsql import format_function, inspect_function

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


def check_tokens(body):
    words = [token.upper() for token in tokens(body)]
    errors = []
    for i, word in enumerate(words):
        prev = words[i - 1] if i else ""
        following = words[i + 1] if i + 1 < len(words) else ""
        if word in FORBIDDEN or word.startswith('"'):
            errors.append("Forbidden procedural token")
        if word == "FROM" and following != "XMLTABLE" and prev not in DATE_PARTS:
            errors.append("Relation access is outside pure profile")
        if prev == "::" and word not in CAST_TYPES:
            errors.append("Unqualified cast target")
        if following == "(" and (word.isidentifier() or word.startswith('"')):
            if word not in CALLS or prev == ".":
                errors.append("Unqualified callable or expression")
    return sorted(set(errors))


def options(node):
    return {
        item["DefElem"]["defname"]: item["DefElem"].get("arg", {})
        for item in node["options"]
    }


def function_body(opts):
    return opts["as"]["List"]["items"][0]["String"]["sval"]


def check_function(sql, contract):
    """Check exact function DDL, token-preserving format and bounded procedure."""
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
    # Require exactly the empty search path and no extra SET clauses.
    settings = [
        item["DefElem"]["arg"]["VariableSetStmt"]
        for item in node["options"]
        if item["DefElem"]["defname"] == "set"
    ]
    if (
        len(settings) != 1
        or settings[0].get("name") != "search_path"
        or len(settings[0].get("args", [])) != 1
        or settings[0]["args"][0].get("A_Const", {}).get("sval", {}).get("sval") != ""
    ):
        errors.append("Pure PL/pgSQL requires empty search path")
    errors.extend(check_tokens(body))
    measures = inspect_function(sql)
    if measures["nesting"] > 3 or measures["dynamic_statements"]:
        errors.append("Procedural complexity or dynamic SQL rejected")
    formatted = format_function(sql)
    formatted_node = json.loads(parse_sql_json(formatted))["stmts"][0]["stmt"][
        "CreateFunctionStmt"
    ]
    formatted_body = function_body(options(formatted_node))
    if inspect_function(formatted) != measures or tokens(body) != tokens(formatted_body):
        errors.append("Formatter changed procedural tokens")
    if sum(bool(line.strip()) for line in formatted_body.splitlines()) > contract[
        "resource_budget"
    ]["max_formatted_loc"]:
        errors.append("Formatted LOC exceeds declared process budget")
    return errors
