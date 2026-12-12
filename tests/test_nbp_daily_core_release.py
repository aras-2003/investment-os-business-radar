"""The disabled core release cannot substitute an unreviewed target or activate a route."""

import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scripts.nbp_daily_core_release import (
    REVIEWS,
    SCOPE,
    make_release,
    validate_evidence,
    validate_readback,
)

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "a" * 40
DIGEST = "b" * 64


class NbpDailyCoreReleaseTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.evidence = {
            "scope": SCOPE,
            "commit": COMMIT,
            "candidate_sha256": DIGEST,
            "project_ref": "x" * 20,
            "baseline_catalog_sha256": "c" * 64,
            "test_baseline_sha256": "d" * 64,
            "test_target_sha256": "e" * 64,
            "legacy_functions_sha256": "f" * 64,
            "reviewed_at": self.now.isoformat(),
            "reviews": dict.fromkeys(REVIEWS, "review fixture"),
            "rulesets": {},
        }

    def test_evidence(self):
        validate_evidence(self.evidence, COMMIT, DIGEST, self.now)
        for key in ("test_target_sha256", "legacy_functions_sha256", "baseline_catalog_sha256"):
            with self.subTest(key=key):
                bad = dict(self.evidence, **{key: "invalid"})
                with self.assertRaises(ValueError):
                    validate_evidence(bad, COMMIT, DIGEST, self.now)
        stale = dict(self.evidence, reviewed_at=(self.now - timedelta(days=2)).isoformat())
        with self.assertRaises(ValueError):
            validate_evidence(stale, COMMIT, DIGEST, self.now)

    def test_readback_disabled(self):
        row = {
            "target": self.evidence["test_target_sha256"],
            "legacy": self.evidence["legacy_functions_sha256"],
            "inactive": True,
            "route_absent": True,
            "pending": 0,
        }
        validate_readback(row, self.evidence)
        for key, bad in (
            ("target", "wrong"),
            ("legacy", "wrong"),
            ("inactive", False),
            ("route_absent", False),
            ("pending", 1),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_readback(dict(row, **{key: bad}), self.evidence)

    def test_target_identity_before_commit(self):
        sql = make_release(COMMIT, lambda _, p: (ROOT / p).read_bytes())
        self.assertTrue(sql.endswith("COMMIT;\n"))
        self.assertLess(sql.index("NBP_DAILY_CORE_TARGET_IDENTITY"), sql.index("COMMIT;"))
        self.assertNotIn("cron.schedule(", sql)
        self.assertNotIn("vault.create_secret(", sql)
