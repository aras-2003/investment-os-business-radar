import base64
import json
import subprocess
import unittest
from contextlib import ExitStack
from datetime import datetime, timezone
from unittest.mock import patch

from scripts.deploy_dol_history import main
from scripts.dol_history_release_inputs import (
    ARCHIVE_COMMIT,
    MANIFEST,
    MANIFEST_COMMIT,
    candidate_digest,
    read_private,
    validate_evidence,
)
from scripts.release_evidence import digest


class DOLReleaseInputTests(unittest.TestCase):
    def test_exact_private_path(self):
        raw = b"fixture"
        row = {
            "type": "file",
            "path": MANIFEST,
            "encoding": "base64",
            "size": len(raw),
            "content": base64.b64encode(raw).decode(),
        }
        self.assertEqual(read_private(MANIFEST_COMMIT, MANIFEST, lambda _: row), raw)
        with self.assertRaisesRegex(ValueError, "PRIVATE_PATH"):
            read_private(ARCHIVE_COMMIT, MANIFEST, lambda _: row)
        row["size"] += 1
        with self.assertRaisesRegex(ValueError, "PRIVATE_LENGTH"):
            read_private(MANIFEST_COMMIT, MANIFEST, lambda _: row)

    def test_candidate_digest_binds_source_bytes(self):
        commit = "a" * 40
        one = candidate_digest(commit, lambda _, path: path.encode())
        two = candidate_digest(commit, lambda _, path: (path + "!").encode())
        self.assertNotEqual(one, two)

    @patch("scripts.deploy_dol_history.psql")
    @patch("scripts.deploy_dol_history.protection_main", return_value=1)
    def test_blocked_protection_never_connects(self, protection, database):
        with patch.dict("os.environ", {"BR_RELEASE_PACKAGE": "DOL_HISTORY"}, clear=True):
            self.assertEqual(main(), 1)
        protection.assert_called_once_with(["--approved"])
        database.assert_not_called()


class DOLProtectedExecutorTests(unittest.TestCase):
    def execute_case(self, *, mode):
        commit = "a" * 40
        candidate = "b" * 64
        baseline = "c" * 64
        target = "d" * 64
        rollback = "BEGIN; ROLLBACK;"
        forward = "BEGIN; COMMIT;"
        evidence = {
            "prod_baseline_catalog_sha256": baseline,
            "live_tick_sha256": "e" * 64,
            "target_catalog_sha256": target,
            "rollback_sql_sha256": digest(rollback.encode()),
            "forward_sql_sha256": digest(forward.encode()),
        }
        if mode == "artifact_drift":
            evidence["forward_sql_sha256"] = "0" * 64
        env = {
            "BR_RELEASE_PACKAGE": "DOL_HISTORY",
            "GITHUB_SHA": commit,
            "CANDIDATE_SHA256": candidate,
            "BR_RELEASE_EVIDENCE": "{}",
            "BR_PROD_DB_CA": "synthetic certificate",
        }
        events = []
        prefix = "scripts.deploy_dol_history."

        def verify_main(value):
            self.assertEqual(value, commit)
            events.append("exact_main")
            if mode == "main_drift" and events.count("exact_main") == 2:
                raise ValueError("main drift")

        def execute_sql(_, sql):
            if sql == rollback:
                events.append("rollback")
                if mode == "rollback_error":
                    raise subprocess.CalledProcessError(1, ["psql"])
                return ""
            if sql == forward:
                events.append("commit")
                if mode == "commit_error":
                    raise subprocess.CalledProcessError(1, ["psql"])
                return ""
            if sql.endswith("READBACK"):
                events.append("readback")
                return json.dumps({"fixture": True})
            events.append("catalog")
            return "0" * 64 if mode == "catalog_drift" else baseline

        with ExitStack() as stack:
            stack.enter_context(patch.dict("os.environ", env, clear=True))
            stack.enter_context(patch(prefix + "protection_main", return_value=0))
            stack.enter_context(patch(prefix + "unwrap_evidence", return_value=evidence))
            stack.enter_context(patch(prefix + "validate_evidence"))
            stack.enter_context(patch(prefix + "candidate_digest", return_value=candidate))
            variant = stack.enter_context(patch(prefix + "validate_variant"))
            if mode == "variant_drift":
                variant.side_effect = ValueError("variant drift")
            stack.enter_context(patch(prefix + "load_private", return_value=([], {})))
            stack.enter_context(patch(prefix + "read_commit_file", return_value=b"fixture"))
            stack.enter_context(patch(prefix + "render", side_effect=[rollback, forward]))
            stack.enter_context(patch(prefix + "database_env", return_value={}))
            stack.enter_context(patch(prefix + "exact_main", side_effect=verify_main))
            stack.enter_context(patch(prefix + "psql", side_effect=execute_sql))
            stack.enter_context(patch(prefix + "readback_sql", return_value="READBACK"))
            check = stack.enter_context(patch(prefix + "validate_readback"))
            if mode == "readback_error":
                check.side_effect = ValueError("readback mismatch")
            result = main()
        return result, events, check

    def test_release_sequence(self):
        result, events, check = self.execute_case(mode="success")
        self.assertEqual(result, 0)
        self.assertEqual(
            events, ["catalog", "exact_main", "rollback", "exact_main", "commit", "readback"]
        )
        check.assert_called_once_with({"fixture": True}, "d" * 64)

    def test_fail_closed_and_never_repeat_write(self):
        cases = {
            "artifact_drift": [],
            "variant_drift": [],
            "catalog_drift": ["catalog"],
            "rollback_error": ["catalog", "exact_main", "rollback"],
            "main_drift": ["catalog", "exact_main", "rollback", "exact_main"],
            "commit_error": ["catalog", "exact_main", "rollback", "exact_main", "commit"],
            "readback_error": [
                "catalog",
                "exact_main",
                "rollback",
                "exact_main",
                "commit",
                "readback",
            ],
        }
        for mode, expected in cases.items():
            with self.subTest(mode=mode):
                result, events, _ = self.execute_case(mode=mode)
                self.assertEqual(result, 1)
                self.assertEqual(events, expected)


class DOLReleaseEvidenceIdentityTests(unittest.TestCase):
    def evidence(self):
        from scripts.dol_history_release import SCOPE
        from scripts.dol_history_release_inputs import REVIEWS

        return {
            "scope": SCOPE,
            "commit": "a" * 40,
            "candidate_sha256": "b" * 64,
            "capture_commit": ARCHIVE_COMMIT,
            "manifest_commit": MANIFEST_COMMIT,
            "baseline_scope_version": 5,
            "target_scope": "DOL_ONLY_V5_PLUS_HISTORY",
            "hosted_test_scope": "ISOLATED_NAMESPACE_ROLLBACK",
            "project_ref": "x" * 20,
            "prod_baseline_catalog_sha256": "c" * 64,
            "hosted_test_normalized_catalog_sha256": "d" * 64,
            "hosted_test_fixture_sql_sha256": "1" * 64,
            "hosted_test_evidence_sha256": "2" * 64,
            "target_catalog_sha256": "d" * 64,
            "live_tick_sha256": "e" * 64,
            "rollback_sql_sha256": "f" * 64,
            "forward_sql_sha256": "0" * 64,
            "reviewed_at": "2026-12-14T00:00:00+00:00",
            "reviews": dict.fromkeys(REVIEWS, "synthetic evidence"),
        }

    def check(self, evidence):
        return validate_evidence(
            evidence, "a" * 40, "b" * 64, datetime(2026, 12, 14, tzinfo=timezone.utc)
        )

    def test_explicit_prod_baseline_and_isolated_hosted_target(self):
        self.check(self.evidence())

    def test_legacy_ambiguous_test_catalog_field_rejected(self):
        evidence = self.evidence()
        evidence["test_catalog_sha256"] = evidence["prod_baseline_catalog_sha256"]
        with self.assertRaisesRegex(ValueError, "RELEASE_IDENTITY"):
            self.check(evidence)

    def test_isolated_normalized_target_mismatch_rejected(self):
        evidence = self.evidence()
        evidence["hosted_test_normalized_catalog_sha256"] = "9" * 64
        with self.assertRaisesRegex(ValueError, "RELEASE_IDENTITY"):
            self.check(evidence)
