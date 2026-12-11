import unittest

from scripts.check_sql import analyze


def func(body):
    return "CREATE FUNCTION f(x numeric) RETURNS numeric LANGUAGE sql AS $$ " + body + " $$;"


class SQLTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(analyze(func("SELECT x * 2")), [])

    def test_parse_failure(self):
        with self.assertRaises(Exception):
            analyze(func("SELECT FROM WHERE"))

    def test_nondeterminism(self):
        self.assertIn("Implicit clock or nondeterministic call", analyze(func("SELECT random()")))

    def test_clock(self):
        self.assertIn("Implicit clock or nondeterministic call", analyze(func("SELECT now()")))

    def test_write(self):
        self.assertIn("Write in atomic computation", analyze(func("DELETE FROM t RETURNING x")))

    def test_definer(self):
        self.assertTrue(
            analyze(func("SELECT x").replace("LANGUAGE sql", "LANGUAGE sql SECURITY DEFINER"))
        )

    def test_loc(self):
        body = " UNION ALL ".join("SELECT " + str(i) for i in range(110))
        self.assertIn("Formatted LOC exceeds declared function class", analyze(func(body)))

    def test_plpgsql_not_qualified(self):
        self.assertIn(
            "PL/pgSQL canonical formatting and semantic checks not yet qualified",
            analyze(
                "CREATE FUNCTION f() RETURNS integer LANGUAGE plpgsql AS $$ BEGIN RETURN 1; END $$;"
            ),
        )
