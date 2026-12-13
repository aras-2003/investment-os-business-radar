"""Negative static qualification for the proposed pure JSONB batch profile."""

import unittest

from scripts.check_pure_jsonb_batch import check_batch_expressions


def function(body):
    return (
        "CREATE FUNCTION investment_os_internal.test_batch(p_rows jsonb) "
        "RETURNS jsonb LANGUAGE plpgsql IMMUTABLE SET search_path = '' "
        f"AS $$ BEGIN {body} END; $$;"
    )


class BatchExpressionsTest(unittest.TestCase):
    def test_local_cte(self):
        sql = function(
            "RETURN (WITH rows AS (SELECT j FROM jsonb_array_elements(p_rows) t(j)) "
            "SELECT jsonb_agg(j) FROM rows);"
        )
        self.assertEqual(check_batch_expressions(sql, set()), [])

    def test_multiple_ctes(self):
        sql = function(
            "RETURN (WITH first AS (SELECT j FROM jsonb_array_elements(p_rows) t(j)), "
            "second AS (SELECT j FROM first) SELECT jsonb_agg(j) FROM second);"
        )
        self.assertEqual(check_batch_expressions(sql, set()), [])

    def test_external_relation(self):
        sql = function("RETURN (SELECT jsonb_agg(j) FROM public.secret_data t(j));")
        self.assertIn("External relation rejected", check_batch_expressions(sql, set()))

    def test_cte_not_visible_in_definition(self):
        sql = function("RETURN (WITH rows AS (SELECT j FROM rows) SELECT jsonb_agg(j) FROM rows);")
        self.assertIn("External relation rejected", check_batch_expressions(sql, set()))

    def test_recursive_cte(self):
        sql = function(
            "RETURN (WITH RECURSIVE rows AS (SELECT p_rows AS j) SELECT jsonb_agg(j) FROM rows);"
        )
        self.assertIn("Recursive CTE rejected", check_batch_expressions(sql, set()))

    def test_unregistered_dependency(self):
        sql = function("RETURN investment_os_internal.other(p_rows);")
        self.assertIn("Unqualified batch callable", check_batch_expressions(sql, set()))
        self.assertEqual(check_batch_expressions(sql, {"investment_os_internal.other"}), [])

    def test_implicit_clock(self):
        sql = function("RETURN jsonb_build_object('timestamp', now());")
        self.assertIn("Unqualified batch callable", check_batch_expressions(sql, set()))

    def test_dynamic_statement(self):
        sql = function("EXECUTE 'SELECT 1'; RETURN p_rows;")
        self.assertIn("Unqualified batch procedural statement", check_batch_expressions(sql, set()))


if __name__ == "__main__":
    unittest.main()
