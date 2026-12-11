import copy
import json
import unittest
from pathlib import Path

from scripts.check_process_contracts import (
    validate_append_only,
    validate_migrations,
    validate_processes,
)

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = json.loads((ROOT / "architecture/processes.json").read_text())
LEDGER = json.loads((ROOT / "architecture/migrations.json").read_text())
SOURCE = REGISTRY["processes"][0]["source"]
TEST = REGISTRY["processes"][0]["test"]
TRACKED = {SOURCE, TEST}
CONTENTS = {SOURCE: (ROOT / SOURCE).read_bytes()}


class ProcessContractTests(unittest.TestCase):
    def test_existing_contract(self):
        self.assertEqual(validate_processes(REGISTRY, TRACKED), [])
        self.assertEqual(validate_migrations(LEDGER, REGISTRY, CONTENTS), [])

    def test_missing_transaction_boundary(self):
        registry = copy.deepcopy(REGISTRY)
        del registry["processes"][0]["transaction_boundary"]
        self.assertTrue(validate_processes(registry, TRACKED))

    def test_missing_test(self):
        self.assertTrue(validate_processes(REGISTRY, {SOURCE}))

    def test_unregistered_source(self):
        self.assertTrue(validate_processes(REGISTRY, TRACKED | {"business-radar/bronze/x.sql"}))

    def test_bad_path_or_layer(self):
        registry = copy.deepcopy(REGISTRY)
        registry["processes"][0]["layer"] = "gold"
        self.assertTrue(validate_processes(registry, TRACKED))
        registry["processes"][0]["source"] = "business-radar/gold/../x.sql"
        self.assertTrue(validate_processes(registry, TRACKED))

    def test_resource_budget(self):
        registry = copy.deepcopy(REGISTRY)
        registry["processes"][0]["resource_budget"]["max_formatted_loc"] = 101
        self.assertTrue(validate_processes(registry, TRACKED))

    def test_unsupported_profile(self):
        registry = copy.deepcopy(REGISTRY)
        registry["processes"][0]["test_profile"] = "unqualified"
        self.assertTrue(validate_processes(registry, TRACKED))

    def test_duplicate_contract(self):
        registry = copy.deepcopy(REGISTRY)
        registry["processes"].append(registry["processes"][0])
        self.assertTrue(validate_processes(registry, TRACKED))

    def test_migration_hash(self):
        self.assertTrue(validate_migrations(LEDGER, REGISTRY, {SOURCE: b"altered"}))

    def test_migration_state(self):
        ledger = copy.deepcopy(LEDGER)
        ledger["migrations"][0]["status"] = "PROD"
        self.assertTrue(validate_migrations(ledger, REGISTRY, CONTENTS))

    def test_migration_dependency(self):
        ledger = copy.deepcopy(LEDGER)
        ledger["migrations"][0]["depends_on"] = ["missing"]
        self.assertTrue(validate_migrations(ledger, REGISTRY, CONTENTS))

    def test_append_only(self):
        self.assertEqual(validate_append_only(LEDGER, copy.deepcopy(LEDGER)), [])
        modified = copy.deepcopy(LEDGER)
        modified["migrations"][0]["rollback"] = "rewritten"
        self.assertTrue(validate_append_only(LEDGER, modified))
        self.assertTrue(validate_append_only(LEDGER, {"migrations": []}))
