import unittest

from scripts.audit_sql_metrics import measure, measure_receipt_route, summarize


def function(name, body):
    return f"CREATE FUNCTION {name}() RETURNS numeric LANGUAGE sql AS $$ {body} $$;"


class SQLMetricTests(unittest.TestCase):
    def test_ast_metrics(self):
        r = measure(
            "SELECT abs(a.x), CASE WHEN a.x > 0 THEN 1 ELSE 0 END FROM a JOIN b ON a.id=b.id"
        )
        self.assertEqual(r["select_nodes"], 1)
        self.assertEqual(r["join_nodes"], 1)
        self.assertEqual(r["case_nodes"], 1)
        self.assertEqual(r["distinct_call_names"], 1)
        self.assertEqual(r["distinct_relation_names"], 2)

    def test_duplicate_normalized(self):
        r = summarize([function("a", "SELECT 1"), function("b", "select 1")])
        self.assertEqual(r["duplicate_normalized_body_groups"], 1)
        self.assertEqual(r["sql_definitions_measured"], 2)

    def test_raw_line_metric(self):
        r = measure("SELECT " + ", ".join(str(i) for i in range(600)))
        self.assertGreater(r["max_raw_line_chars"], 1000)
        self.assertGreater(r["formatted_loc"], 1)

    def test_unsupported_is_visible(self):
        r = summarize(
            ["CREATE FUNCTION f() RETURNS integer LANGUAGE plpgsql AS $$ BEGIN RETURN 1; END $$;"]
        )
        self.assertEqual(r["unsupported_definitions"], 1)
        self.assertEqual(r["sql_definitions_measured"], 0)

    def test_literal_not_call(self):
        r = measure("SELECT 'now() JOIN a'")
        self.assertEqual(r["function_calls"], 0)
        self.assertEqual(r["join_nodes"], 0)

    def test_receipt_route_ddl_metrics(self):
        route = "DO $$ BEGIN NULL; END $$;" + "".join(
            f"CREATE TRIGGER t{i} BEFORE INSERT ON demo FOR EACH ROW EXECUTE FUNCTION bind();"
            for i in range(3)
        )
        result = measure_receipt_route(route)
        self.assertEqual(result["statements"], 4)
        self.assertEqual(result["triggers"], 3)
        with self.assertRaises(ValueError):
            measure_receipt_route(route + "GRANT SELECT ON demo TO anon;")
