import copy
import unittest

from scripts.check_schema_drift import compare, is_clean


def manifest():
    return {
        "manifest_version": 1,
        "scope": "postgres_catalog_v1",
        "server_version_num": 170012,
        "schemas": ["private_example"],
        "records": [
            {
                "kind": "schema",
                "identity": ["private_example"],
                "definition_sha256": "a" * 64,
                "acl_sha256": "b" * 64,
            },
            {
                "kind": "relation",
                "identity": ["private_example", "table_one"],
                "definition_sha256": "a" * 64,
                "acl_sha256": "b" * 64,
            },
        ],
    }


class SchemaDriftTests(unittest.TestCase):
    def setUp(self):
        self.expected = manifest()
        self.observed = copy.deepcopy(self.expected)

    def test_exact_match(self):
        self.observed["records"].reverse()
        self.assertTrue(is_clean(compare(self.expected, self.observed)))

    def test_acl_only(self):
        self.observed["records"][1]["acl_sha256"] = "c" * 64
        result = compare(self.expected, self.observed)
        self.assertEqual(result["by_kind"]["relation"]["acl_changed"], 1)
        self.assertEqual(result["by_kind"]["relation"]["definition_changed"], 0)
        self.assertFalse(is_clean(result))

    def test_definition_change(self):
        self.observed["records"][1]["definition_sha256"] = "c" * 64
        result = compare(self.expected, self.observed)
        self.assertEqual(result["by_kind"]["relation"]["definition_changed"], 1)

    def test_missing_and_unexpected(self):
        self.observed["records"][1]["identity"][1] = "another_table"
        result = compare(self.expected, self.observed)["by_kind"]["relation"]
        self.assertEqual(result["missing"], 1)
        self.assertEqual(result["unexpected"], 1)

    def test_duplicate(self):
        self.observed["records"].append(copy.deepcopy(self.observed["records"][1]))
        with self.assertRaises(ValueError):
            compare(self.expected, self.observed)

    def test_missing_schema(self):
        self.observed["records"].pop(0)
        with self.assertRaises(ValueError):
            compare(self.expected, self.observed)

    def test_missing_schema_even_when_both_equal(self):
        self.observed["schemas"].append("missing")
        with self.assertRaises(ValueError):
            compare(self.observed, self.observed)

    def test_scope_and_version_mismatch(self):
        self.observed["server_version_num"] += 1
        self.assertFalse(is_clean(compare(self.expected, self.observed)))
        self.observed["scope"] = "unknown"
        with self.assertRaises(ValueError):
            compare(self.expected, self.observed)

    def test_no_private_identity_in_report(self):
        report = compare(self.expected, self.observed)
        self.assertNotIn("private_example", str(report))
        self.assertNotIn("table_one", str(report))

    def test_invalid_digest(self):
        self.observed["records"][1]["acl_sha256"] = "not-a-hash"
        with self.assertRaises(ValueError):
            compare(self.expected, self.observed)
