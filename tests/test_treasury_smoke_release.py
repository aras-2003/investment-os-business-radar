import json
import subprocess
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from scripts.deploy_treasury_smoke import POLL_COUNT, run_smoke
from scripts.treasury_smoke_candidate import make_dispatch, make_finalize, make_readback
from scripts.treasury_smoke_release import REVIEWS, SCOPE, candidate_digest, validate_evidence

COMMIT = "a" * 40
ID = "00000000-0000-4000-8000-000000000001"
DIGEST = "b" * 64


class SmokeReleaseTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.candidate = candidate_digest(COMMIT)
        self.evidence = {
            "scope": SCOPE,
            "commit": COMMIT,
            "candidate_sha256": self.candidate,
            "project_ref": "x" * 20,
            "recurring_activation_allowed": False,
            "max_dispatches": 1,
            "bronze_catalog_sha256": DIGEST,
            "core_catalog_sha256": DIGEST,
            "legacy_catalog_sha256": DIGEST,
            "reviewed_at": self.now.isoformat(),
            "reviews": dict.fromkeys(REVIEWS, "reviewed"),
            "rulesets": {},
        }
        self.receipt = {
            "execution_id": ID,
            "state": "SUCCEEDED",
            "claimed": True,
            "reason": None,
            "capture_id": ID,
            "capture_digest_ok": True,
            "capture_bytes": 100,
            "source_profile": "US_TREASURY_STATIC",
        }
        self.check_main = Mock()
        self.sleep = Mock()

    def run_candidate(self, execute):
        return run_smoke(
            COMMIT, execute, self.check_main, sleep=self.sleep, clock=lambda: 0
        )

    def test_private_identity(self):
        validate_evidence(self.evidence, COMMIT, self.candidate, self.now)
        for changes in (
            {"recurring_activation_allowed": True},
            {"max_dispatches": True},
            {"max_dispatches": 2},
            {"reviews": {}},
            {"reviewed_at": (self.now - timedelta(days=2)).isoformat()},
            {"candidate_sha256": DIGEST},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_evidence(self.evidence | changes, COMMIT, self.candidate, self.now)

    def test_rollback_one_dispatch_and_bound_poll(self):
        execute = Mock(side_effect=["", ID, "PENDING", "SUCCEEDED", json.dumps(self.receipt)])
        self.assertEqual(self.run_candidate(execute), self.receipt)
        calls = [call.args for call in execute.call_args_list]
        forward = make_dispatch(COMMIT)
        self.assertEqual(calls[0], (forward.removesuffix("COMMIT;\n") + "ROLLBACK;\n",))
        self.assertEqual(calls[1], (forward,))
        bound = ("-v", f"execution_id={ID}")
        self.assertEqual(calls[2:4], [(make_finalize(), *bound)] * 2)
        self.assertEqual(calls[4], (make_readback(), *bound))
        self.assertEqual(self.check_main.call_count, 4)

    def test_ambiguous_dispatch_never_retried(self):
        execute = Mock(side_effect=["", subprocess.TimeoutExpired("psql", 120)])
        with self.assertRaises(subprocess.TimeoutExpired):
            self.run_candidate(execute)
        self.assertEqual(execute.call_count, 2)

    def test_preflight_failure_never_dispatches(self):
        execute = Mock(side_effect=ValueError("rejected"))
        with self.assertRaises(ValueError):
            self.run_candidate(execute)
        execute.assert_called_once()

    def test_terminal_failure_and_poll_bound(self):
        for outcomes, count in (
            (["", ID, "FAILED"], 3),
            (["", ID] + ["PENDING"] * POLL_COUNT, 2 + POLL_COUNT),
        ):
            execute = Mock(side_effect=outcomes)
            with self.assertRaises(ValueError):
                self.run_candidate(execute)
            self.assertEqual(execute.call_count, count)

    def test_main_drift_after_rehearsal_never_dispatches(self):
        self.check_main.side_effect = [None, ValueError("main drift")]
        execute = Mock(return_value="")
        with self.assertRaises(ValueError):
            self.run_candidate(execute)
        execute.assert_called_once()
