import os
import unittest
from pathlib import Path

from scripts.check_adapter_candidate import AUTHORITY, validate_candidate
from scripts.check_quality import allowed_bootstrap_path

ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / AUTHORITY).read_text()


@unittest.skipUnless(os.environ.get("PG_FORMAT"), "Requires pinned formatter")
class AuthorityTests(unittest.TestCase):
    def test_exact_authority(self):
        self.assertEqual(validate_candidate(SQL, authority=True), [])

    def test_changed_approval(self):
        self.assertTrue(
            validate_candidate(
                SQL.replace("automation_status = 'APPROVED'", "TRUE"), authority=True
            )
        )

    def test_application_still_blocked(self):
        self.assertFalse(
            allowed_bootstrap_path("business-radar/bronze/nbp/dispatch_authorized_v1.sql")
        )
