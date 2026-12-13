"""The daily activation candidate is scoped, immutable and rollback-only."""

import unittest
from pathlib import Path

from scripts.nbp_daily_activation_candidate import (
    SETTINGS,
    TEMPLATE,
    candidate_digest,
    make_candidate,
    sql_literal,
)

COMMIT = "a" * 40


def read_template(commit, path):
    if commit != COMMIT or path != TEMPLATE:
        raise ValueError("unexpected template identity")
    return (Path(__file__).resolve().parents[1] / path).read_bytes()


class NbpDailyActivationCandidateTests(unittest.TestCase):
    def test_candidate_exact_scope_and_rollback(self):
        sql = make_candidate(COMMIT, read_template)
        self.assertTrue(sql.startswith("BEGIN;\n"))
        self.assertTrue(sql.endswith("ROLLBACK;\n"))
        self.assertNotIn("COMMIT;", sql)
        self.assertNotIn("@PRIVATE_MONITORING@", sql)
        self.assertNotIn("@PRESERVE@", sql)
        self.assertNotIn("cron.schedule(", sql)
        self.assertNotIn("net.http_get(", sql)
        self.assertIn("cron.alter_job(legacy_job,active=>false)", sql)
        self.assertIn("cron.alter_job(shared_job,active=>true)", sql)
        self.assertLess(
            sql.index("cron.alter_job(legacy_job"), sql.index("cron.alter_job(shared_job")
        )
        self.assertIn("NBP_MONITORING_CATALOG", sql)
        self.assertIn("NBP_ACTIVATION_CORE_OR_ACL", sql)
        for setting in SETTINGS:
            self.assertIn(f":'{setting}'", sql)
        self.assertEqual(len(candidate_digest(COMMIT, read_template)), 64)
        self.assertEqual(
            candidate_digest(COMMIT, read_template), candidate_digest(COMMIT, read_template)
        )

    def test_reject_invalid_commit_and_template(self):
        with self.assertRaises(ValueError):
            make_candidate("main", read_template)
        with self.assertRaises(ValueError):
            make_candidate(COMMIT, lambda *_: b"@PRIVATE_MONITORING@")
        with self.assertRaises(ValueError):
            make_candidate(
                COMMIT, lambda *_: read_template(COMMIT, TEMPLATE) + b"@PRIVATE_MONITORING@"
            )

    def test_sql_literal_escapes_quotes(self):
        self.assertEqual(sql_literal("a'b"), "'a''b'")
