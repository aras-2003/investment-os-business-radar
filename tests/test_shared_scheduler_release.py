import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from pglast.parser import parse_sql_json

from scripts.deploy_shared_scheduler import main
from scripts.release_packages import execute_package, verify_artifact
from scripts.shared_scheduler_candidate import REGISTER_DISABLED
from scripts.shared_scheduler_release import (
    REVIEWS,
    SCOPE,
    candidate_digest,
    make_forward,
    make_readback,
    validate_evidence,
)

COMMIT = "a" * 40
DIGEST = "b" * 64


class SharedSchedulerReleaseTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.evidence = {
            "scope": SCOPE,
            "commit": COMMIT,
            "candidate_sha256": DIGEST,
            "project_ref": "x" * 20,
            "test_catalog_sha256": "c" * 64,
            "core_catalog_sha256": "d" * 64,
            "legacy_catalog_sha256": "e" * 64,
            "reviewed_at": self.now.isoformat(),
            "reviews": {key: "synthetic" for key in REVIEWS},
            "rulesets": {},
        }

    def test_inactive_only_and_sql(self):
        forward = make_forward()
        self.assertIn(REGISTER_DISABLED, forward)
        self.assertTrue(forward.startswith("BEGIN;"))
        self.assertTrue(forward.endswith("COMMIT;\n"))
        self.assertNotIn("active=>true", forward)
        self.assertNotIn("CREATE EXTENSION", forward)
        self.assertNotIn("GRANT ", forward)
        self.assertEqual(forward.count("cron.schedule("), 1)
        self.assertLess(
            forward.index("SCHEDULER_CORE_NOT_DISABLED"), forward.index("cron.schedule(")
        )
        self.assertIn("SCHEDULER_CATALOG_DRIFT", forward)
        readback = make_readback()
        self.assertTrue(readback.startswith("BEGIN READ ONLY;"))
        self.assertNotIn("cron.schedule(", readback)
        for sql in (forward, readback):
            for name in ("bronze", "core", "legacy"):
                sql = sql.replace(f":'expected_{name}'", "'fixture'")
            self.assertTrue(parse_sql_json(sql))
        self.assertRegex(candidate_digest(COMMIT), r"^[a-f0-9]{64}$")

    def test_evidence_fail_closed(self):
        validate_evidence(self.evidence, COMMIT, DIGEST, self.now)
        for change in (
            {"scope": "TREASURY_DISABLED_CORE_PRODUCTION_RELEASE_V1"},
            {"core_catalog_sha256": "bad"},
            {"legacy_catalog_sha256": "bad"},
            {"reviewed_at": (self.now - timedelta(days=2)).isoformat()},
            {"reviews": {}},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_evidence(self.evidence | change, COMMIT, DIGEST, self.now)

    def test_package_dispatch(self):
        with patch("scripts.shared_scheduler_release.verify", return_value=DIGEST) as verify:
            self.assertEqual(verify_artifact("SHARED_SCHEDULER", "owner/repo", COMMIT, "1"), DIGEST)
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_shared_scheduler.main", return_value=0) as execute:
            self.assertEqual(execute_package("SHARED_SCHEDULER"), 0)
            execute.assert_called_once_with()

    def test_no_write_without_approval(self):
        with (
            patch.dict("os.environ", {"BR_RELEASE_PACKAGE": "SHARED_SCHEDULER"}, clear=True),
            patch("scripts.deploy_shared_scheduler.protection_main", return_value=1),
            patch("scripts.deploy_shared_scheduler.psql") as sql,
        ):
            self.assertEqual(main(), 1)
            sql.assert_not_called()
