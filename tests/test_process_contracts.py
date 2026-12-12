import copy
import hashlib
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
TRACKED = {row[key] for row in REGISTRY["processes"] for key in ("source", "test")}
TRACKED.update(row[key] for row in LEDGER["migrations"] for key in ("path", "test"))
TRACKED.update(
    row["contract"]["dependency_fixture"]
    for row in LEDGER["migrations"]
    if "dependency_fixture" in row["contract"]
)
CONTENTS = {row["path"]: (ROOT / row["path"]).read_bytes() for row in LEDGER["migrations"]}


class ProcessContractTests(unittest.TestCase):
    def test_existing_contract(self):
        self.assertEqual(validate_processes(REGISTRY, TRACKED), [])
        self.assertEqual(validate_migrations(LEDGER, REGISTRY, CONTENTS, TRACKED), [])

    def test_missing_transaction_boundary(self):
        registry = copy.deepcopy(REGISTRY)
        del registry["processes"][0]["transaction_boundary"]
        self.assertTrue(validate_processes(registry, TRACKED))

    def test_missing_test(self):
        self.assertTrue(validate_processes(REGISTRY, {SOURCE}))

    def test_missing_append_fixture(self):
        for row in REGISTRY["processes"]:
            if "dependency_fixture" in row:
                with self.subTest(process=row["id"]):
                    self.assertTrue(
                        validate_processes(REGISTRY, TRACKED - {row["dependency_fixture"]})
                    )

    def test_unregistered_source(self):
        extra = "business-radar/bronze/x.sql"
        self.assertTrue(
            validate_migrations(LEDGER, REGISTRY, {**CONTENTS, extra: b"x"}, TRACKED | {extra})
        )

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

    def test_control_plane_pure_planner_only(self):
        row = copy.deepcopy(
            next(r for r in REGISTRY["processes"] if r["test_profile"] == "pure_plpgsql_v1")
        )
        row.update(
            id="C.SHARED.PLAN.001",
            layer="control-plane",
            source="business-radar/control-plane/orchestration/synthetic_plan.sql",
            type="PLAN",
            **{"class": "atomic"},
        )
        row["resource_budget"]["max_formatted_loc"] = 100
        registry = {"contract_schema_version": 1, "processes": [row]}
        tracked = TRACKED | {row["source"]}
        self.assertEqual(validate_processes(registry, tracked), [])
        for field, invalid in (
            ("id", "B.SHARED.PLAN.001"),
            ("type", "DISPATCH"),
            ("side_effects", ["network"]),
            ("test_profile", "pure_sql_atom_v1"),
        ):
            bad = copy.deepcopy(registry)
            bad["processes"][0][field] = invalid
            self.assertTrue(validate_processes(bad, tracked))

    def test_duplicate_contract(self):
        registry = copy.deepcopy(REGISTRY)
        registry["processes"].append(registry["processes"][0])
        self.assertTrue(validate_processes(registry, TRACKED))

    def test_migration_hash(self):
        self.assertTrue(
            validate_migrations(LEDGER, REGISTRY, {**CONTENTS, SOURCE: b"altered"}, TRACKED)
        )

    def test_migration_state(self):
        ledger = copy.deepcopy(LEDGER)
        ledger["migrations"][0]["status"] = "PROD"
        self.assertTrue(validate_migrations(ledger, REGISTRY, CONTENTS, TRACKED))

    def test_migration_dependency(self):
        ledger = copy.deepcopy(LEDGER)
        ledger["migrations"][0]["depends_on"] = ["missing"]
        self.assertTrue(validate_migrations(ledger, REGISTRY, CONTENTS, TRACKED))

    def test_append_only(self):
        self.assertEqual(validate_append_only(LEDGER, copy.deepcopy(LEDGER)), [])
        modified = copy.deepcopy(LEDGER)
        modified["migrations"][0]["rollback"] = "rewritten"
        self.assertTrue(validate_append_only(LEDGER, modified))
        self.assertTrue(validate_append_only(LEDGER, {"migrations": []}))

    def test_contract_cannot_change_without_version(self):
        registry = copy.deepcopy(REGISTRY)
        registry["processes"][0]["algorithm"] = "changed algorithm"
        self.assertTrue(validate_migrations(LEDGER, registry, CONTENTS, TRACKED))

    def test_append_version_preserves_previous_artifact_and_contract(self):
        registry = copy.deepcopy(REGISTRY)
        ledger = copy.deepcopy(LEDGER)
        row = registry["processes"][0]
        new_path = "business-radar/bronze/nbp/transport_status_v2.sql"
        row.update(source=new_path, version="2.0.0")
        entry = copy.deepcopy(ledger["migrations"][0])
        entry.update(
            id="BR-B-NBP-TEST-V2",
            version="2.0.0",
            path=new_path,
            sha256=hashlib.sha256(b"synthetic new version").hexdigest(),
            depends_on=["BR-B-NBP-01"],
            contract=copy.deepcopy(row),
        )
        ledger["migrations"].append(entry)
        contents = {**CONTENTS, new_path: b"synthetic new version"}
        tracked = TRACKED | {new_path}
        self.assertEqual(validate_append_only(LEDGER, ledger), [])
        self.assertEqual(validate_processes(registry, tracked), [])
        self.assertEqual(validate_migrations(ledger, registry, contents, tracked), [])
        entry["depends_on"] = []
        self.assertTrue(validate_migrations(ledger, registry, contents, tracked))
