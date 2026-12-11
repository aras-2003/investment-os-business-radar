import copy
import unittest

from scripts.check_function_drift import compare, is_clean


def manifest():
    return {
        "manifest_version": 1,
        "server_version_num": 170011,
        "schemas": ["example"],
        "functions": [
            {
                "schema_name": "example",
                "function_name": "ratio",
                "identity_args": "x numeric",
                "language": "sql",
                "definition_sha256": "a" * 64,
            },
            {
                "schema_name": "example",
                "function_name": "ratio",
                "identity_args": "x integer",
                "language": "plpgsql",
                "definition_sha256": "b" * 64,
            },
        ],
    }


class DriftTests(unittest.TestCase):
    def setUp(self):
        self.expected = manifest()
        self.observed = copy.deepcopy(self.expected)

    def test_exact_match(self):
        self.assertTrue(is_clean(compare(self.expected, self.observed)))

    def test_changed_definition(self):
        self.observed["functions"][0]["definition_sha256"] = "c" * 64
        self.assertEqual(compare(self.expected, self.observed)["changed"], 1)

    def test_changed_signature(self):
        self.observed["functions"][0]["identity_args"] = "x text"
        report = compare(self.expected, self.observed)
        self.assertEqual(report["missing"], 1)
        self.assertEqual(report["unexpected"], 1)

    def test_duplicate_identity_rejected(self):
        self.observed["functions"].append(copy.deepcopy(self.observed["functions"][0]))
        with self.assertRaises(ValueError):
            compare(self.expected, self.observed)

    def test_empty_manifest_rejected(self):
        self.observed["functions"] = []
        with self.assertRaises(ValueError):
            compare(self.expected, self.observed)

    def test_version_mismatch(self):
        self.observed["server_version_num"] = 170012
        self.assertFalse(is_clean(compare(self.expected, self.observed)))

    def test_scope_mismatch(self):
        self.observed["schemas"].append("other")
        self.assertFalse(is_clean(compare(self.expected, self.observed)))

    def test_no_private_identity_in_report(self):
        self.observed["functions"][0]["function_name"] = "private_example"
        self.assertNotIn("private_example", str(compare(self.expected, self.observed)))
