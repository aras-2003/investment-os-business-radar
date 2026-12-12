import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from scripts.deploy_treasury_route import main
from scripts.treasury_route_release import (
    PACKAGE,
    REVIEWS,
    SCOPE,
    candidate_digest,
    make_forward,
    make_readback,
    validate_evidence,
)

COMMIT = "a" * 40


class TreasuryRouteReleaseTests(unittest.TestCase):
    def test_disabled_only(self):
        forward = make_forward(COMMIT)
        self.assertIn("'approved',true,'enabled',false", forward)
        self.assertIn("'role' IS DISTINCT FROM 'anon'", forward)
        self.assertIn("PERFORM vault.create_secret", forward)
        self.assertNotIn("vault.update_secret", forward)
        self.assertNotIn("net.http_post(", forward)
        self.assertNotIn("cron.alter_job", forward)
        self.assertNotIn("vault.create_secret", make_readback())
        self.assertEqual(len(candidate_digest(COMMIT)), 64)

    def test_evidence(self):
        now = datetime.now(timezone.utc)
        record = {
            "scope": SCOPE,
            "commit": COMMIT,
            "candidate_sha256": "b" * 64,
            "project_ref": "x" * 20,
            "reviewed_at": now.isoformat(),
            "activation_allowed": False,
            "gateway_key_name": "br_dol_edge_gateway_jwt_v1",
            "bronze_catalog_sha256": "c" * 64,
            "core_catalog_sha256": "d" * 64,
            "legacy_catalog_sha256": "e" * 64,
            "reviews": dict.fromkeys(REVIEWS, "synthetic"),
            "rulesets": {},
        }
        validate_evidence(record, COMMIT, "b" * 64, now)
        for change in (
            {"activation_allowed": True},
            {"gateway_key_name": "arbitrary_key"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_evidence(record | change, COMMIT, "b" * 64, now)

    def test_no_write_without_approval(self):
        with (
            patch.dict("os.environ", {"BR_RELEASE_PACKAGE": PACKAGE}, clear=True),
            patch("scripts.deploy_treasury_route.protection_main", return_value=1),
            patch("scripts.deploy_treasury_route.psql") as sql,
        ):
            self.assertEqual(main(), 1)
            sql.assert_not_called()
