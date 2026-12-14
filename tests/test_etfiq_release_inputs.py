"""Fail-closed tests for the source-local, read-only ETFIQ input inventory."""

import hashlib
import unittest

from scripts.etfiq_release_inputs import git_blob, inspect


class EtfiqReleaseInputsTests(unittest.TestCase):
    def setUp(self):
        self.raw = {
            "business-radar/bronze/etfiq/base.sql": b"SELECT 1;\n",
            "business-radar/control-plane/orchestration/etfiq_page.sql": b"SELECT 2;\n",
        }
        paths = list(self.raw)
        self.base = self.entry("BR-B-ETFIQ-BASE", "B.ETFIQ.BASE.001", paths[0], "base", [])
        self.page = self.entry(
            "BR-C-ETFIQ-PAGE",
            "C.ETFIQ.PAGE.001",
            paths[1],
            "investment_os_internal.br_page",
            [self.base["id"]],
        )
        self.spec = {
            "schema_version": 1,
            "scope": "ETFIQ_TEST_INPUT_CLOSURE_ONLY",
            "rehearsed_main": "a" * 40,
            "canonical": [
                {key: self.base[key] for key in ("id", "process_id", "path", "sha256")}
            ],
            "pending": [
                {
                    "name": "page",
                    "implementation": self.page["contract"]["implementation"],
                    "git_blob": git_blob(self.raw[paths[1]]),
                    "phase": "activation_only",
                }
            ],
        }

    def entry(self, mid, pid, path, impl, deps):
        return {
            "id": mid,
            "process_id": pid,
            "path": path,
            "sha256": hashlib.sha256(self.raw[path]).hexdigest(),
            "status": "TEST_ONLY",
            "depends_on": deps,
            "contract": {"source": path, "id": pid, "implementation": impl},
        }

    def check(self, entries, qualified=lambda _: True):
        return inspect(self.spec, {"migrations": entries}, self.raw.__getitem__, qualified)

    def test_exact_complete_closure_is_not_release_authority(self):
        result = self.check([self.base, self.page])
        self.assertEqual(result["status"], "TEST_INPUT_CLOSURE_COMPLETE")
        self.assertEqual(result["matched"], 2)
        self.assertEqual(result["activation_only"], ["page"])
        self.assertFalse(result["production_authorized"])

    def test_missing_admission_blocks(self):
        result = self.check([self.base])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["pending_admission"], ["page"])

    def test_new_source_even_with_rewritten_ledger_digest_blocks(self):
        self.raw[self.page["path"]] = b"SELECT 3;\n"
        self.page["sha256"] = hashlib.sha256(self.raw[self.page["path"]]).hexdigest()
        result = self.check([self.base, self.page])
        self.assertIn("page:ARTIFACT_DRIFT", result["blockers"])

    def test_unqualified_and_wrong_order_block(self):
        result = self.check([self.page, self.base])
        self.assertTrue(any("DEPENDENCY_NOT_IN_ORDERED_CLOSURE" in x for x in result["blockers"]))
        result = self.check([self.base, self.page], lambda entry: entry is not self.page)
        self.assertIn("page:UNQUALIFIED", result["blockers"])

    def test_unknown_dependency_blocks(self):
        self.page["depends_on"].append("UNREHEARSED")
        result = self.check([self.base, self.page])
        self.assertEqual(result["status"], "BLOCKED")

    def test_duplicate_identity_blocks(self):
        duplicate = self.page | {"id": "DUPLICATE"}
        result = self.check([self.base, self.page, duplicate])
        self.assertIn("page:AMBIGUOUS_ADMISSION", result["blockers"])
