import os
import unittest

from scripts.check_plpgsql import check_function, format_function, inspect_function


def function(body):
    return "CREATE FUNCTION example() RETURNS integer LANGUAGE plpgsql AS $$ " + body + " $$;"


class PLpgSQLTests(unittest.TestCase):
    def test_simple_parser(self):
        self.assertEqual(
            inspect_function(function("BEGIN RETURN 1; END;")),
            {"nesting": 0, "dynamic_statements": 0},
        )

    def test_dynamic_sql(self):
        self.assertEqual(
            inspect_function(function("BEGIN EXECUTE 'SELECT 1'; RETURN 1; END;"))[
                "dynamic_statements"
            ],
            1,
        )

    def test_nesting(self):
        sql = function("BEGIN IF true THEN IF true THEN RETURN 1; END IF; END IF; END;")
        self.assertEqual(inspect_function(sql)["nesting"], 2)

    def test_invalid_body(self):
        with self.assertRaises(Exception):
            inspect_function(function("BEGIN RETURN 1"))

    @unittest.skipUnless(os.environ.get("PG_FORMAT"), "Requires pinned formatter")
    def test_formatter_idempotent(self):
        raw = function("begin return 1; end;")
        formatted = format_function(raw)
        self.assertEqual(format_function(formatted), formatted)
        self.assertEqual(check_function(formatted), [])
        self.assertIn("Noncanonical PL/pgSQL formatting", check_function(raw))

    @unittest.skipUnless(os.environ.get("PG_FORMAT"), "Requires pinned formatter")
    def test_dynamic_statement_blocked(self):
        sql = format_function(function("BEGIN EXECUTE 'SELECT 1'; RETURN 1; END;"))
        self.assertIn("Dynamic SQL requires explicit review", check_function(sql))
