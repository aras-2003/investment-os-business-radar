import copy
import unittest

from scripts.check_metric_inventory import is_complete, reconcile


def contract(code):
    return {
        "id": code,
        "layer": "silver",
        "kind": "calculation",
        "version": "1",
        "purpose": "Synthetic ratio",
        "algorithm": "x / y",
        "inputs": ["x", "y"],
        "output": "ratio",
        "unit": "dimensionless",
        "period": "date",
        "scope": "entity",
        "freshness_rule": "synthetic",
        "qualification_rule": "synthetic",
        "missing_rule": "null",
        "point_in_time_rule": "no future inputs",
        "lineage_rule": "input IDs",
        "implementation_ref": "synthetic_handler",
        "tests": {
            k: "synthetic_test_" + k
            for k in ("positive", "negative", "missing", "pit", "lineage", "replay")
        },
    }


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.inventory = {"indicator_codes": ["A", "B"]}
        self.contracts = {"metrics": [contract("A"), contract("B")]}

    def check(self):
        return reconcile(self.inventory, self.contracts)

    def test_exact_match(self):
        self.assertTrue(is_complete(self.check()))

    def test_missing(self):
        self.contracts["metrics"].pop()
        self.assertEqual(self.check()["missing_contracts"], 1)

    def test_extra_same_count(self):
        self.contracts["metrics"][1] = contract("C")
        result = self.check()
        self.assertEqual(result["missing_contracts"], 1)
        self.assertEqual(result["unknown_contracts"], 1)

    def test_duplicate(self):
        self.contracts["metrics"].append(copy.deepcopy(self.contracts["metrics"][0]))
        self.assertEqual(self.check()["duplicate_contract_ids"], 1)

    def test_empty(self):
        self.assertFalse(is_complete(reconcile({"indicator_codes": []}, {"metrics": []})))

    def test_missing_algorithm(self):
        self.contracts["metrics"][0]["algorithm"] = ""
        self.assertEqual(self.check()["incomplete_contracts"], 1)

    def test_missing_pit_test(self):
        del self.contracts["metrics"][0]["tests"]["pit"]
        self.assertEqual(self.check()["incomplete_contracts"], 1)

    def test_malformed(self):
        self.inventory["indicator_codes"].append(None)
        self.assertEqual(self.check()["malformed_records"], 1)

    def test_no_ids_in_output(self):
        self.inventory["indicator_codes"].append("SYNTHETIC_HIDDEN_CODE")
        self.assertNotIn("SYNTHETIC_HIDDEN_CODE", str(self.check()))
