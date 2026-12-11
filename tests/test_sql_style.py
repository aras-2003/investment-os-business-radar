import unittest

from scripts.check_sql_style import canonical_body, check_bodies


def function(body):
    return f"CREATE FUNCTION f(x numeric) RETURNS numeric LANGUAGE sql AS $$ {body} $$;"


class SQLStyleTests(unittest.TestCase):
    def test_canonical(self):
        self.assertEqual(check_bodies(function(canonical_body("SELECT x * 2"))), [])

    def test_noncanonical(self):
        self.assertIn("Noncanonical SQL-language body", check_bodies(function("select x*2")))

    def test_trivial_body(self):
        self.assertEqual(check_bodies(function("SELECT x * 2")), [])

    def test_unsupported(self):
        sql = "CREATE FUNCTION f() RETURNS integer LANGUAGE plpgsql AS $$ BEGIN RETURN 1; END $$;"
        self.assertIn("Unsupported function formatting contract", check_bodies(sql))
