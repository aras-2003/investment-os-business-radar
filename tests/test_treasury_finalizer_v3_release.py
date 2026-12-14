import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from scripts.deploy_treasury_finalizer_v3 import main
from scripts.release_packages import execute_package, verify_artifact
from scripts.treasury_finalizer_v3_release import (
    PACKAGE,
    REVIEWS,
    SCOPE,
    SETTINGS,
    make_forward,
    make_readback,
    sources,
    validate_evidence,
)

COMMIT = "a" * 40
DIGEST = "b" * 64


def read_source(commit, path):
    return Path(path).read_bytes()


class TreasuryFinalizerV3ReleaseTests(unittest.TestCase):
    def test_exact_create_only_package(self):
        forward = make_forward(COMMIT, read_source)
        readback = make_readback(COMMIT, read_source)
        self.assertEqual(forward.count("CREATE FUNCTION "), 1)
        self.assertEqual(forward.count("CREATE TABLE "), 1)
        self.assertEqual(forward.count("REVOKE ALL ON FUNCTION "), 1)
        self.assertTrue(forward.endswith("COMMIT;\n"))
        self.assertTrue(readback.startswith("BEGIN READ ONLY;"))
        self.assertNotIn("CREATE FUNCTION ", readback)
        self.assertNotIn("CREATE TABLE ", readback)
        self.assertNotIn("CREATE OR REPLACE FUNCTION ", forward)
        for forbidden in ("net.http_post(", "vault.update_secret", "cron.alter_job"):
            self.assertNotIn(forbidden, forward)
        _, ddl = sources(COMMIT, read_source)
        self.assertEqual(forward.count(ddl), 1)
        self.assertEqual(
            ddl.count("INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1"), 1
        )
        self.assertIn("TREASURY_FINALIZER_V3_EVENT_CATALOG", forward)
        self.assertIn("TREASURY_FINALIZER_V3_EVENT_CATALOG", readback)
        with self.assertRaises(ValueError):
            sources(COMMIT, lambda *_: b"tampered")

    def test_evidence(self):
        now = datetime.now(timezone.utc)
        record = {
            "scope": SCOPE,
            "commit": COMMIT,
            "candidate_sha256": DIGEST,
            "project_ref": "x" * 20,
            "reviewed_at": now.isoformat(),
            **dict.fromkeys(SETTINGS.values(), "c" * 64),
            "smoke_execution_id": "00000000-0000-4000-8000-000000000001",
            "canonical_ingest_authorized": False,
            "activation_allowed": False,
            "reviews": dict.fromkeys(REVIEWS, "synthetic"),
            "rulesets": {},
        }
        validate_evidence(record, COMMIT, DIGEST, now)
        for change in (
            {"canonical_ingest_authorized": True},
            {"parser_sha256": "bad"},
            {"event_catalog_sha256": "bad"},
            {"activation_allowed": True},
            {"smoke_execution_id": "bad"},
            {"commit": "d" * 40},
            {"reviews": {}},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_evidence(record | change, COMMIT, DIGEST, now)

    def test_protected_dispatch_and_no_write_without_approval(self):
        with patch("scripts.treasury_finalizer_v3_release.verify", return_value=DIGEST) as verify:
            self.assertEqual(verify_artifact(PACKAGE, "owner/repo", COMMIT, "1"), DIGEST)
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_treasury_finalizer_v3.main", return_value=0) as execute:
            self.assertEqual(execute_package(PACKAGE), 0)
            execute.assert_called_once_with()
        with (
            patch.dict("os.environ", {"BR_RELEASE_PACKAGE": PACKAGE}, clear=True),
            patch("scripts.deploy_treasury_finalizer_v3.protection_main", return_value=1),
            patch("scripts.deploy_treasury_finalizer_v3.psql") as sql,
        ):
            self.assertEqual(main(), 1)
            sql.assert_not_called()
