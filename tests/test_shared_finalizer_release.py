import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from scripts.release_packages import execute_package, verify_artifact
from scripts.shared_finalizer_release import (
    CANDIDATE_SHA256,
    PACKAGE,
    REVIEWS,
    prepare,
    validate_evidence,
)

COMMIT = "a" * 40


class SharedFinalizerReleaseTests(unittest.TestCase):
    def test_exact_dispatch(self):
        with patch("scripts.shared_finalizer_release.verify_main") as ci:
            self.assertEqual(verify_artifact(PACKAGE, "owner/repo", COMMIT, "1"), CANDIDATE_SHA256)
            ci.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_shared_finalizer.main", return_value=0) as deploy:
            self.assertEqual(execute_package(PACKAGE), 0)
            deploy.assert_called_once_with()

    def test_reject_valid_but_unpinned_private_manifest(self):
        files = {
            "forward.sql": b"SELECT 1;",
            "rollback.sql": b"SELECT 2;",
            "verification.sql": b"SELECT 3;",
            "test-evidence.json": b"{}",
        }
        manifest = {
            "schema_version": 1,
            "package": PACKAGE,
            "scope": "TEST_REHEARSED_CANDIDATE",
            "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()},
        }
        files["manifest.json"] = json.dumps(manifest).encode()

        def read(package, private, name):
            self.assertEqual(package, PACKAGE)
            self.assertEqual(private, COMMIT)
            return files[name]

        with self.assertRaises(ValueError):
            prepare(COMMIT, read)
        with patch(
            "scripts.shared_finalizer_release.CANDIDATE_SHA256",
            hashlib.sha256(files["manifest.json"]).hexdigest(),
        ):
            self.assertEqual(prepare(COMMIT, read), ("SELECT 1;", "SELECT 3;"))
            files["forward.sql"] = b"SELECT 9;"
            with self.assertRaises(ValueError):
                prepare(COMMIT, read)

    def test_no_evidence_or_wrong_digest(self):
        with self.assertRaises((ValueError, KeyError)):
            validate_evidence({}, COMMIT, CANDIDATE_SHA256, datetime.now(timezone.utc))
        with self.assertRaises(ValueError):
            validate_evidence(
                {"scope": "OTHER"}, COMMIT, CANDIDATE_SHA256, datetime.now(timezone.utc)
            )

    def test_exact_fresh_review_and_dependency_inventory(self):
        now = datetime.now(timezone.utc)
        deps = {f"synthetic.function_{i}()": "b" * 64 for i in range(7)}
        fingerprint = hashlib.sha256(
            json.dumps(deps, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        evidence = {
            "scope": "SHARED_FINALIZER_PRODUCTION_RELEASE_V1",
            "commit": COMMIT,
            "candidate_sha256": CANDIDATE_SHA256,
            "private_commit": "b" * 40,
            "project_ref": "x" * 20,
            "reviewed_at": now.isoformat(),
            "reviews": {key: "synthetic-review-reference" for key in REVIEWS},
            "dependencies": deps,
            "rulesets": {},
        }
        with patch("scripts.shared_finalizer_release.DEPENDENCIES_SHA256", fingerprint):
            validate_evidence(evidence, COMMIT, CANDIDATE_SHA256, now)
            with self.assertRaises(ValueError):
                validate_evidence(evidence, COMMIT, CANDIDATE_SHA256, now + timedelta(days=2))
            deps["synthetic.function_0()"] = "c" * 64
            with self.assertRaises(ValueError):
                validate_evidence(evidence, COMMIT, CANDIDATE_SHA256, now)
