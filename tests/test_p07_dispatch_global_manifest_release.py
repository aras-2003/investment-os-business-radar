import unittest
from datetime import datetime, timezone

from scripts.p07_dispatch_global_manifest_release import (
    CANDIDATE_SHA256,
    SCOPE,
    read_only_baseline,
    transaction_body,
    validate_evidence,
)


class DispatchManifestReleaseTests(unittest.TestCase):
    def test_exact_owner_evidence_scope(self):
        now = datetime.now(timezone.utc)
        commit = "a" * 40
        evidence = {
            "scope": SCOPE,
            "commit": commit,
            "candidate_sha256": CANDIDATE_SHA256,
            "private_commit": "b" * 40,
            "project_ref": "x" * 20,
            "manifest_install_allowed": True,
            "scheduler_change_allowed": False,
            "source_rights_change_allowed": False,
            "sec_activation_allowed": False,
            "replay_allowed": False,
            "reviewed_at": now.isoformat(),
            "rulesets": {},
            "reviews": {
                name: "qualified"
                for name in ("exact_source", "authorization_lineage", "shared_guards", "rollback")
            },
        }
        validate_evidence(evidence, commit, CANDIDATE_SHA256, now)
        for key in ("scheduler_change_allowed", "sec_activation_allowed", "replay_allowed"):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    validate_evidence(
                        dict(evidence, **{key: True}), commit, CANDIDATE_SHA256, now
                    )
        with self.assertRaises(ValueError):
            validate_evidence(evidence, commit, "0" * 64, now)

    def test_exact_transaction_body(self):
        self.assertEqual(transaction_body(b"-- candidate\nBEGIN;\nSELECT 1;\nCOMMIT;"), "SELECT 1;")
        for raw in (b"SELECT 1;", b"BEGIN;\nCOMMIT;\nCOMMIT;", b"BEGIN;\n\\i file\nCOMMIT;"):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    transaction_body(raw)

    def test_read_only_baseline_does_not_remove_identity_checks(self):
        sql = "\n".join(
            (
                "SET LOCAL lock_timeout='3s';",
                "DO $p07$ BEGIN",
                " IF current_user<>'postgres' THEN RAISE EXCEPTION 'IDENTITY'; END IF;",
                " IF NOT pg_try_advisory_xact_lock(1) THEN RAISE EXCEPTION 'BUSY'; END IF;",
                " IF EXISTS(SELECT 1 FROM unnest(ARRAY[1]) k) THEN RAISE EXCEPTION 'BUSY'; END IF;",
                " LOCK TABLE internal.control IN SHARE ROW EXCLUSIVE MODE;",
                " IF EXISTS(SELECT 1 FROM internal.control) "
                "THEN RAISE EXCEPTION 'PENDING'; END IF;",
                "END $p07$;",
                "CREATE TABLE internal.manifest (id integer);",
            )
        )
        result = read_only_baseline(sql)
        self.assertIn("IDENTITY", result)
        self.assertIn("PENDING", result)
        self.assertNotIn("LOCK TABLE", result)
        self.assertNotIn("pg_try_advisory", result)
        self.assertNotIn("CREATE TABLE", result)
        with self.assertRaises(ValueError):
            read_only_baseline(sql.replace(" LOCK TABLE ", " LOCK TABLE " + "\n LOCK TABLE "))


if __name__ == "__main__":
    unittest.main()
