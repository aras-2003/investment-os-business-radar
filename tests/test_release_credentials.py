import unittest
from unittest.mock import patch

from scripts.check_release_credentials import credential_errors


class CredentialTests(unittest.TestCase):
    def test_missing_values(self):
        self.assertEqual(
            credential_errors({}),
            [
                "DB_HOST_MISSING_OR_INVALID",
                "DB_PASSWORD_MISSING",
                "DB_CA_MISSING",
                "EVIDENCE_MISSING",
            ],
        )

    def test_invalid_pem(self):
        env = {
            "BR_PROD_DB_HOST": "aws-0-region.pooler.supabase.com",
            "BR_PROD_DB_PASSWORD": "synthetic",
            "BR_PROD_DB_CA": "not a certificate",
            "BR_RELEASE_EVIDENCE": "{}",
        }
        self.assertEqual(credential_errors(env), ["DB_CA_INVALID_PEM"])
        with patch("ssl.create_default_context") as context:
            self.assertEqual(credential_errors(env), [])
            context.assert_called_once_with(cadata="not a certificate")
