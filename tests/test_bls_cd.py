import base64
import unittest
from datetime import datetime, timezone

from scripts.check_package_cd_protection import check_approval
from scripts.deploy_bls_cutover import (
    BASELINE,
    PRIVATE,
    PUBLIC,
    REVIEWS,
    dependency_guard,
    exact_private_main,
    private_file,
    validate_evidence,
)

PUBLIC_SHA = "a" * 40
PRIVATE_SHA = "b" * 40
CANDIDATE = "c" * 64
NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)


def approval():
    return {
        "state": "approved",
        "user": {"login": PUBLIC.split("/")[0]},
        "environments": [{"name": "production"}],
        "comment": f"BLS {PUBLIC_SHA} {PRIVATE_SHA} {CANDIDATE}",
    }


def evidence():
    return {
        "scope": "BLS_PRODUCTION_RELEASE_V1",
        "commit": PUBLIC_SHA,
        "private_commit": PRIVATE_SHA,
        "candidate_sha256": CANDIDATE,
        "project_ref": "x" * 20,
        "inventory_sha256": CANDIDATE,
        "gold_inventory_sha256": CANDIDATE,
        "rehearsal_manifest_sha256": CANDIDATE,
        "reviewed_at": NOW.isoformat(),
        "reviews": dict.fromkeys(REVIEWS, "private review reference"),
        "rulesets": {},
    }


class BLSCDTests(unittest.TestCase):
    def test_exact_owner_approval(self):
        check_approval([approval()], PUBLIC.split("/")[0], PUBLIC_SHA, CANDIDATE, "BLS", PRIVATE_SHA)
        for rows in ([], [approval(), approval()], [approval() | {"state": "rejected"}]):
            with self.assertRaises(ValueError):
                check_approval(
                    rows, PUBLIC.split("/")[0], PUBLIC_SHA, CANDIDATE, "BLS", PRIVATE_SHA
                )
        wrong = approval() | {"comment": f"BLS {PUBLIC_SHA} {PUBLIC_SHA} {CANDIDATE}"}
        with self.assertRaises(ValueError):
            check_approval([wrong], PUBLIC.split("/")[0], PUBLIC_SHA, CANDIDATE, "BLS", PRIVATE_SHA)

    def test_private_main_identity(self):
        def fetch(path):
            if path == "":
                return {"full_name": PRIVATE, "private": True}
            return {"name": "main", "commit": {"sha": PRIVATE_SHA}}

        exact_private_main(PRIVATE_SHA, fetch)
        with self.assertRaises(ValueError):
            exact_private_main(PUBLIC_SHA, fetch)
        with self.assertRaises(ValueError):
            exact_private_main(PRIVATE_SHA, lambda path: fetch(path) | {"private": False})

    def test_private_read_is_bounded_and_exact(self):
        raw = b"private fixture"
        row = {
            "type": "file",
            "path": BASELINE,
            "encoding": "base64",
            "size": len(raw),
            "content": base64.b64encode(raw).decode(),
        }
        self.assertEqual(private_file(PRIVATE_SHA, BASELINE, lambda _: row), raw)
        with self.assertRaises(ValueError):
            private_file(PRIVATE_SHA, "scripts/unreviewed.py", lambda _: row)
        with self.assertRaises(ValueError):
            private_file(PRIVATE_SHA, BASELINE, lambda _: row | {"size": 1})

    def test_evidence_exact_fresh_and_complete(self):
        validate_evidence(evidence(), PUBLIC_SHA, PRIVATE_SHA, CANDIDATE, NOW)
        for changes in (
            {"private_commit": PUBLIC_SHA},
            {"reviewed_at": "2026-12-10T12:00:00+00:00"},
            {"reviews": {}},
            {"inventory_sha256": "wrong"},
        ):
            with self.assertRaises(ValueError):
                validate_evidence(evidence() | changes, PUBLIC_SHA, PRIVATE_SHA, CANDIDATE, NOW)

    def test_dependency_guard_quotes_as_data(self):
        sql = dependency_guard({"public.f(p text DEFAULT '$deps
        self.assertIn("BLS_DEPENDENCY_DRIFT", sql)
        self.assertIn("pg_get_function_identity_arguments", sql)
)": CANDIDATE})
        self.assertNotIn("DEFAULT", sql)
        self.assertEqual(sql.count("$deps$"), 2)
        self.assertIn("convert_from(decode(", sql)
        self.assertIn("BLS_DEPENDENCY_DRIFT", sql)
        self.assertIn("pg_get_function_identity_arguments", sql)
