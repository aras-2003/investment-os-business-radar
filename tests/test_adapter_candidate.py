import os
import unittest
from pathlib import Path

from scripts.check_adapter_candidate import (
    CANDIDATE,
    MOCK,
    lexical_tokens,
    validate_candidate,
    validate_mock,
)
from scripts.check_quality import allowed_bootstrap_path

ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / CANDIDATE).read_text()
STUB = (ROOT / MOCK).read_text()


@unittest.skipUnless(os.environ.get("PG_FORMAT"), "Requires pinned formatter")
class AdapterCandidateTests(unittest.TestCase):
    def test_exact_source(self):
        self.assertEqual(validate_candidate(SQL), [])

    def test_changed_endpoint(self):
        changed = SQL.replace("https://api.nbp.pl/", "https://example.invalid/")
        self.assertTrue(validate_candidate(changed))

    def test_extra_ddl(self):
        self.assertTrue(validate_candidate(SQL + "\nDROP TABLE example;\n"))

    def test_privilege_escalation(self):
        self.assertTrue(validate_candidate(SQL.replace("SECURITY INVOKER", "SECURITY DEFINER")))

    def test_literal_not_whitespace(self):
        self.assertNotEqual(
            lexical_tokens(SQL),
            lexical_tokens(
                SQL.replace("Invalid paired request IDs", "Invalid  paired request IDs")
            ),
        )

    def test_mock_exact(self):
        self.assertEqual(validate_mock(STUB), [])

    def test_mock_tamper(self):
        self.assertTrue(validate_mock(STUB.replace("15000", "10000")))

    def test_candidate_not_application_admitted(self):
        self.assertFalse(allowed_bootstrap_path("business-radar/bronze/nbp/enqueue_pair_v1.sql"))
