"""Protected inactive direct SQL release scope and fail-closed execution."""

import unittest
from pathlib import Path

from scripts.eodhd_direct_sql_release import (
    PACKAGE,
    PROFILES,
    SIGNATURES,
    candidate_digest,
    execute,
    plan,
)
from scripts.release_packages import require_package

COMMIT = "a" * 40
BASE = "b" * 64
RECEIPT = "c" * 64


def read(_, path):
    return Path(path).read_bytes()


class DirectSqlReleaseTest(unittest.TestCase):
    def test_exact_scope(self):
        self.assertEqual(require_package(PACKAGE), PACKAGE)
        self.assertEqual(len(PROFILES), 7)
        self.assertEqual(len(SIGNATURES), 8)
        self.assertEqual(len(candidate_digest(COMMIT, read)), 64)
        body, inverse, verify = plan(COMMIT, BASE, read)
        self.assertNotIn("CREATE OR REPLACE FUNCTION investment_os_internal.br_control_tick", body)
        self.assertNotIn("COMMIT;", body + inverse + verify)
        self.assertEqual(inverse.count("DROP FUNCTION"), 8)
        self.assertNotIn("CASCADE", inverse)
        self.assertIn("P01_DIRECT_DRIFT", body)
        self.assertIn("P01_DIRECT_ACL", verify)

    def test_immutable_source_and_baseline(self):
        with self.assertRaises(ValueError):
            candidate_digest(COMMIT, lambda _, __: b"bad")
        with self.assertRaises(ValueError):
            plan(COMMIT, "invalid", read)

    def test_sequence_and_readback(self):
        calls = []

        def run(sql):
            calls.append(sql)
            return RECEIPT

        result = execute(
            COMMIT,
            BASE,
            authorize=lambda: True,
            run=run,
            before_commit=lambda: calls.append("AUTHORIZED"),
            read=read,
        )
        self.assertEqual(result, RECEIPT)
        self.assertTrue(calls[0].endswith("ROLLBACK;\n"))
        self.assertIn("DROP FUNCTION", calls[1])
        self.assertEqual(calls[2], "AUTHORIZED")
        self.assertTrue(calls[3].endswith("COMMIT;\n"))
        self.assertTrue(calls[4].startswith("BEGIN READ ONLY;"))

    def test_inverse_mismatch_never_commits(self):
        results = iter([RECEIPT, "d" * 64])
        with self.assertRaises(ValueError):
            execute(
                COMMIT,
                BASE,
                authorize=lambda: True,
                run=lambda _: next(results),
                before_commit=lambda: self.fail("commit must not be reached"),
                read=read,
            )

    def test_revoked_authority_never_commits(self):
        allowed = iter([True, False])
        with self.assertRaises(ValueError):
            execute(
                COMMIT,
                BASE,
                authorize=lambda: next(allowed),
                run=lambda _: RECEIPT,
                before_commit=lambda: self.fail("commit must not be reached"),
                read=read,
            )
