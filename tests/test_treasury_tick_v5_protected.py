"""Fail-closed protected activation and same-artifact execution tests."""

import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from scripts.deploy_treasury_tick_v5 import main
from scripts.release_packages import execute_package, verify_artifact
from scripts.treasury_tick_v5_release import PACKAGE, REVIEWS, SCOPE, SETTINGS, validate_evidence

COMMIT = "a" * 40
DIGEST = "b" * 64
MODULE = "scripts.deploy_treasury_tick_v5"
FORWARD = "BEGIN;\nSELECT 1;\nCOMMIT;\n"
READBACK = "BEGIN READ ONLY;\nSELECT 1;\nROLLBACK;\n"


def record(now):
    return {
        "scope": SCOPE,
        "commit": COMMIT,
        "candidate_sha256": DIGEST,
        "project_ref": "x" * 20,
        "reviewed_at": now.isoformat(),
        **dict.fromkeys(SETTINGS.values(), "c" * 64),
        "smoke_execution_id": "00000000-0000-4000-8000-000000000001",
        "canonical_ingest_authorized": False,
        "activation_allowed": True,
        "reviews": dict.fromkeys(REVIEWS, "synthetic"),
        "rulesets": {},
    }


class TreasuryTickV5ProtectedTests(unittest.TestCase):
    def test_exact_evidence(self):
        now = datetime.now(timezone.utc)
        evidence = record(now)
        validate_evidence(evidence, COMMIT, DIGEST, now)
        for change in (
            {"activation_allowed": False},
            {"event_catalog_sha256": "bad"},
            {"canonical_ingest_authorized": True},
            {"candidate_sha256": "d" * 64},
            {"reviews": {key: "x" for key in REVIEWS - {"committed_reversal"}}},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_evidence(evidence | change, COMMIT, DIGEST, now)

    def test_dispatch_and_approval_denial(self):
        with patch("scripts.treasury_tick_v5_release.verify", return_value=DIGEST) as verify:
            self.assertEqual(verify_artifact(PACKAGE, "owner/repo", COMMIT, "1"), DIGEST)
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch(f"{MODULE}.main", return_value=0) as execute:
            self.assertEqual(execute_package(PACKAGE), 0)
            execute.assert_called_once_with()
        with (
            patch.dict("os.environ", {"BR_RELEASE_PACKAGE": PACKAGE}, clear=True),
            patch(f"{MODULE}.protection_main", return_value=1),
            patch(f"{MODULE}.psql") as sql,
        ):
            self.assertEqual(main(), 1)
            sql.assert_not_called()

    def test_rehearsal_commit_and_readback_order(self):
        self.exercise(None, 0, [FORWARD.replace("COMMIT;", "ROLLBACK;"), FORWARD, READBACK])

    def test_rehearsal_failure_stops_before_commit(self):
        self.exercise(OSError("synthetic"), 1, [FORWARD.replace("COMMIT;", "ROLLBACK;")])

    def exercise(self, failure, expected, statements):
        evidence = record(datetime.now(timezone.utc))
        env = {
            "BR_RELEASE_PACKAGE": PACKAGE,
            "GITHUB_SHA": COMMIT,
            "CANDIDATE_SHA256": DIGEST,
            "BR_RELEASE_EVIDENCE": "synthetic",
            "BR_PROD_DB_CA": "synthetic certificate",
        }
        with (
            patch.dict("os.environ", env, clear=True),
            patch(f"{MODULE}.protection_main", return_value=0),
            patch(f"{MODULE}.unwrap_evidence", return_value=evidence),
            patch(f"{MODULE}.candidate_digest", return_value=DIGEST),
            patch(f"{MODULE}.make_forward", return_value=FORWARD),
            patch(f"{MODULE}.make_readback", return_value=READBACK),
            patch(f"{MODULE}.database_env", return_value={}),
            patch(f"{MODULE}.exact_main") as current,
            patch(f"{MODULE}.psql", side_effect=failure) as sql,
        ):
            self.assertEqual(main(), expected)
            self.assertEqual([call.args[1] for call in sql.call_args_list], statements)
            self.assertEqual(current.call_count, 1 if failure else 2)
