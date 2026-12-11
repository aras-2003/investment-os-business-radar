"""Conservative PL/pgSQL parser and formatter qualification on synthetic functions."""

import json
import os
import subprocess

from pglast.parser import parse_plpgsql_json

STRUCTURAL = {
    "PLpgSQL_stmt_block",
    "PLpgSQL_stmt_if",
    "PLpgSQL_stmt_case",
    "PLpgSQL_stmt_loop",
    "PLpgSQL_stmt_while",
    "PLpgSQL_stmt_fori",
    "PLpgSQL_stmt_fors",
    "PLpgSQL_stmt_forc",
    "PLpgSQL_stmt_dynfors",
    "PLpgSQL_stmt_foreach_a",
}
DYNAMIC = {"PLpgSQL_stmt_dynexecute", "PLpgSQL_stmt_dynfors"}


def complexity(value, depth=0):
    maximum = depth
    dynamic = 0
    if isinstance(value, dict):
        for key, child in value.items():
            current = depth + int(key in STRUCTURAL)
            nested, count = complexity(child, current)
            maximum = max(maximum, nested)
            dynamic += count + int(key in DYNAMIC)
    elif isinstance(value, list):
        for child in value:
            nested, count = complexity(child, depth)
            maximum = max(maximum, nested)
            dynamic += count
    return maximum, dynamic


def inspect_function(sql):
    ast = json.loads(parse_plpgsql_json(sql))
    depth, dynamic = complexity(ast)
    return {"nesting": max(0, depth - 1), "dynamic_statements": dynamic}


def format_function(sql, executable=None):
    formatter = executable or os.environ["PG_FORMAT"]
    result = subprocess.run(
        [
            formatter,
            "--no-rcfile",
            "--spaces",
            "4",
            "--keyword-case",
            "2",
            "--type-case",
            "1",
            "--no-extra-line",
            "-",
        ],
        input=sql,
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    return result.stdout


def check_function(sql):
    before = inspect_function(sql)
    formatted = format_function(sql)
    after = inspect_function(formatted)
    if before != after:
        raise ValueError("Formatter changed structural measurements")
    errors = []
    if after["nesting"] > 3:
        errors.append("Procedural nesting exceeds three")
    if after["dynamic_statements"]:
        errors.append("Dynamic SQL requires explicit review")
    if sql.strip() != formatted.strip():
        errors.append("Noncanonical PL/pgSQL formatting")
    return errors
