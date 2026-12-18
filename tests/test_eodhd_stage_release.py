"""Offline qualification for the immutable rollback-only stage planner."""

import json
import unittest
from pathlib import Path

from pglast import ast, parse_sql
from pglast.enums import TransactionStmtKind

from scripts import eodhd_stage_release as stage

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "a" * 40


def read(_commit, path):
    return (ROOT / path).read_bytes()


class StagePlanTest(unittest.TestCase):
    def test_exact_plan_is_deterministic_and_rollback_only(self):
        plan = stage.prepare_rehearsal(COMMIT, read)
        self.assertEqual(plan, stage.prepare_rehearsal(COMMIT, read))
        self.assertEqual(len(plan.sql_sha256), 64)
        self.assertTrue(plan.sql.startswith("BEGIN;\n"))
        self.assertTrue(plan.sql.endswith("ROLLBACK;\n"))
        self.assertNotIn("COMMIT;", plan.sql)
        self.assertNotIn("GRANT EXECUTE", plan.sql)
        self.assertNotIn("cron.schedule(", plan.sql)
        self.assertNotIn("cron.unschedule(", plan.sql)
        self.assertEqual(plan.sql.count("CREATE FUNCTION "), 8)
        self.assertEqual(plan.sql.count("CREATE TABLE "), 1)
        self.assertEqual(plan.sql.count("CREATE TRIGGER "), 1)

    def test_parsed_top_level_effects(self):
        statements = [item.stmt for item in parse_sql(stage.prepare_rehearsal(COMMIT, read).sql)]
        transactions = [item.kind for item in statements if isinstance(item, ast.TransactionStmt)]
        self.assertEqual(
            transactions,
            [TransactionStmtKind.TRANS_STMT_BEGIN, TransactionStmtKind.TRANS_STMT_ROLLBACK],
        )
        allowed = (
            ast.TransactionStmt,
            ast.VariableSetStmt,
            ast.DoStmt,
            ast.CreateFunctionStmt,
            ast.GrantStmt,
            ast.CreateTrigStmt,
            ast.CreateStmt,
            ast.AlterTableStmt,
        )
        self.assertTrue(all(isinstance(item, allowed) for item in statements))
        for item in statements:
            if isinstance(item, ast.GrantStmt):
                self.assertFalse(item.is_grant)
            if isinstance(item, ast.CreateFunctionStmt):
                self.assertFalse(item.replace)

    def test_exact_sources_once_read_and_ordered(self):
        calls = []

        def record(commit, path):
            self.assertEqual(commit, COMMIT)
            calls.append(path)
            return read(commit, path)

        plan = stage.prepare_rehearsal(COMMIT, record)
        manifest = json.loads(read(COMMIT, stage.PIN))
        sources = manifest["sources"]
        positions = [plan.sql.index(read(COMMIT, item["path"]).decode()) for item in sources]
        self.assertEqual(positions, sorted(positions))
        for item in manifest["prerequisites"]:
            self.assertNotIn(read(COMMIT, item["path"]).decode(), plan.sql)
        self.assertEqual(len(calls), len(set(calls)))

    def test_manifest_and_source_mutation_rejected(self):
        manifest = json.loads(read(COMMIT, stage.PIN))
        paths = [stage.PIN] + [
            item["path"] for item in manifest["sources"] + manifest["prerequisites"]
        ]
        for target in paths:
            with self.subTest(target=target):

                def tamper(commit, path):
                    raw = read(commit, path)
                    return raw + b"\n" if path == target else raw

                with self.assertRaisesRegex(ValueError, "drift"):
                    stage.prepare_rehearsal(COMMIT, tamper)

    def test_ledger_drift_rejected(self):
        manifest = json.loads(read(COMMIT, stage.PIN))
        target = manifest["sources"][0]["id"]
        for field, value in (("status", "PROD"), ("depends_on", []), ("sha256", "0" * 64)):
            with self.subTest(field=field):

                def tamper(commit, path):
                    raw = read(commit, path)
                    if path != stage.LEDGER:
                        return raw
                    ledger = json.loads(raw)
                    next(entry for entry in ledger["migrations"] if entry["id"] == target)[
                        field
                    ] = value
                    return json.dumps(ledger).encode()

                with self.assertRaisesRegex(ValueError, "Ledger drift"):
                    stage.prepare_rehearsal(COMMIT, tamper)

    def test_requires_full_commit(self):
        for invalid in ("main", "HEAD", "a" * 39, "a" * 41):
            with self.assertRaises(ValueError):
                stage.prepare_rehearsal(invalid, read)

    def test_security_and_scope_checks_before_rollback(self):
        sql = stage.prepare_rehearsal(COMMIT, read).sql
        for marker in (
            "P01_STAGE_EXISTING_BRIDGE",
            "P01_STAGE_FUNCTION_SECURITY",
            "P01_STAGE_FUNCTION_ACL",
            "P01_STAGE_PUBLIC_TABLE_ACL",
            "P01_STAGE_TABLE_ACL",
            "P01_STAGE_RLS",
            "P01_STAGE_TRIGGER",
            "P01_STAGE_UNEXPECTED_DATA",
            "P01_STAGE_CRON_DRIFT",
        ):
            self.assertIn(marker, sql)
        self.assertLess(sql.index("p01_stage_pre"), sql.index("CREATE FUNCTION"))
        self.assertLess(sql.index("p01_stage_post"), sql.index("ROLLBACK;"))


if __name__ == "__main__":
    unittest.main()
