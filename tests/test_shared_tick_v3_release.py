import subprocess
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from scripts.deploy_shared_tick_v3 import main
from scripts.shared_tick_v3_release import (
    BASELINE,
    PACKAGE,
    REVIEWS,
    SCOPE,
    TARGET,
    candidate_digest,
    make_forward,
    make_readback,
    validate_evidence,
)


class SharedTickV3ReleaseTests(unittest.TestCase):
    def test_exact_forward(self):
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        forward = make_forward(commit)
        self.assertIn(BASELINE, forward)
        self.assertIn(TARGET, forward)
        self.assertIn("CONTROL_TICK_WRONG_TRANSPORT", forward)
        self.assertIn("SHARED_TICK_TREASURY_ROUTE_NOT_DISABLED_OR_DRIFT", forward)
        self.assertNotIn("vault.update_secret", forward)
        self.assertNotIn("cron.alter_job", forward)
        self.assertTrue(forward.endswith("COMMIT;\n"))
        self.assertTrue(make_readback().startswith("BEGIN READ ONLY;"))
        self.assertEqual(len(candidate_digest(commit)), 64)
        with self.assertRaises(ValueError):
            make_forward("a" * 40, lambda *args: b"changed")

    def test_private_evidence(self):
        now = datetime.now(timezone.utc)
        record = {
            "scope": SCOPE,
            "commit": "a" * 40,
            "candidate_sha256": "b" * 64,
            "project_ref": "x" * 20,
            "reviewed_at": now.isoformat(),
            "activation_allowed": False,
            "baseline_tick_sha256": BASELINE,
            "test_target_tick_sha256": TARGET,
            "reviews": dict.fromkeys(REVIEWS, "synthetic"),
            "rulesets": {},
        }
        validate_evidence(record, "a" * 40, "b" * 64, now)
        with self.assertRaises(ValueError):
            validate_evidence(record | {"activation_allowed": True}, "a" * 40, "b" * 64, now)

    def test_no_write_without_approval(self):
        with (
            patch.dict("os.environ", {"BR_RELEASE_PACKAGE": PACKAGE}, clear=True),
            patch("scripts.deploy_shared_tick_v3.protection_main", return_value=1),
            patch("scripts.deploy_shared_tick_v3.psql") as sql,
        ):
            self.assertEqual(main(), 1)
            sql.assert_not_called()
