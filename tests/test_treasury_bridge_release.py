import subprocess
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from scripts.deploy_treasury_bridge import main
from scripts.treasury_bridge_release import (
    PACKAGE,
    REVIEWS,
    SCOPE,
    candidate_digest,
    make_forward,
    make_readback,
    validate_evidence,
)

COMMIT = "a" * 40


class TreasuryBridgeReleaseTests(unittest.TestCase):
    def test_pinned_forward_and_readback(self):
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        forward = make_forward(commit)
        self.assertTrue(forward.startswith("BEGIN;"))
        self.assertTrue(forward.endswith("COMMIT;\n"))
        self.assertIn("CREATE SCHEMA br_worker_private", forward)
        self.assertIn("TREASURY_BRIDGE_DISABLED_CLAIM", forward)
        self.assertNotIn("cron.alter_job", forward)
        self.assertTrue(make_readback().startswith("BEGIN READ ONLY;"))
        self.assertNotIn("CREATE SCHEMA", make_readback())
        self.assertEqual(len(candidate_digest(commit)), 64)
        with self.assertRaises(ValueError):
            make_forward(COMMIT, lambda *args: b"changed")

    def test_private_boundary_required(self):
        now = datetime.now(timezone.utc)
        record = {
            "scope": SCOPE,
            "commit": COMMIT,
            "candidate_sha256": "b" * 64,
            "project_ref": "x" * 20,
            "reviewed_at": now.isoformat(),
            "activation_allowed": False,
            "bronze_catalog_sha256": "c" * 64,
            "core_catalog_sha256": "d" * 64,
            "legacy_catalog_sha256": "e" * 64,
            "api_config": {
                "source": "DASHBOARD",
                "exposed_schemas": ["public", "graphql_public"],
                "evidence_ref": "synthetic",
            },
            "reviews": dict.fromkeys(REVIEWS, "synthetic"),
            "rulesets": {},
        }
        validate_evidence(record, COMMIT, "b" * 64, now)
        with self.assertRaises(ValueError):
            validate_evidence(record | {"activation_allowed": True}, COMMIT, "b" * 64, now)
        record["api_config"]["exposed_schemas"].append("br_worker_private")
        with self.assertRaises(ValueError):
            validate_evidence(record, COMMIT, "b" * 64, now)

    def test_no_write_without_approval(self):
        with (
            patch.dict("os.environ", {"BR_RELEASE_PACKAGE": PACKAGE}, clear=True),
            patch("scripts.deploy_treasury_bridge.protection_main", return_value=1),
            patch("scripts.deploy_treasury_bridge.psql") as sql,
        ):
            self.assertEqual(main(), 1)
            sql.assert_not_called()
