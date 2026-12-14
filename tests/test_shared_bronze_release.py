import json
import unittest
from unittest.mock import patch

from scripts.release_evidence import LEDGER, digest
from scripts.release_packages import execute_package, verify_artifact
from scripts.run_shared_bronze_release import rehearsal_forward
from scripts.shared_bronze_release import MIGRATIONS, PATHS, make_forward

COMMIT = "a" * 40


class SharedBronzeReleaseTests(unittest.TestCase):
    def setUp(self):
        self.files = {path: f"-- synthetic {path}\n".encode() for path in PATHS}
        self.rows = [
            {
                "id": migration,
                "path": path,
                "status": "TEST_ONLY",
                "depends_on": [MIGRATIONS[index - 1]] if index else [],
                "sha256": digest(self.files[path]),
            }
            for index, (migration, path) in enumerate(zip(MIGRATIONS, PATHS, strict=True))
        ]

    def read(self, commit, path):
        if path == LEDGER:
            return json.dumps(
                {"scope": "PUBLIC_TEST_REHEARSAL_ONLY", "migrations": self.rows}
            ).encode()
        return self.files[path]

    def test_exact_order_and_guard(self):
        sql = make_forward(COMMIT, self.read)
        self.assertTrue(sql.startswith("BEGIN;"))
        self.assertTrue(sql.endswith("COMMIT;\n"))
        self.assertIn("SHARED_BRONZE_TARGET_DRIFT", sql)
        self.assertIn("SHARED_BRONZE_POSTCONDITION", sql)
        self.assertLess(sql.index(PATHS[0]), sql.index(PATHS[1]))
        self.assertLess(sql.index(PATHS[1]), sql.index(PATHS[2]))

    def test_digest_and_order_fail_closed(self):
        self.files[PATHS[0]] += b"-- drift"
        with self.assertRaises(ValueError):
            make_forward(COMMIT, self.read)
        self.files[PATHS[0]] = f"-- synthetic {PATHS[0]}\n".encode()
        self.rows.reverse()
        with self.assertRaises(ValueError):
            make_forward(COMMIT, self.read)

    def test_package_dispatch(self):
        with patch("scripts.shared_bronze_release.verify", return_value="b" * 64) as verify:
            self.assertEqual(verify_artifact("BRONZE", "owner/repo", COMMIT, "1"), "b" * 64)
            verify.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_shared_bronze.main", return_value=0) as execute:
            self.assertEqual(execute_package("BRONZE"), 0)
            execute.assert_called_once_with()

    def test_create_only_release_stays_pinned_at_v4(self):
        baseline = make_forward(COMMIT, self.read)
        self.rows.append({"id": "BR-B-SHARED-05"})
        self.assertEqual(make_forward(COMMIT, self.read), baseline)
        self.rows.append({"id": "BR-B-SHARED-06"})
        with self.assertRaises(ValueError):
            make_forward(COMMIT, self.read)

    def test_v6_is_only_an_offline_rehearsal(self):
        baseline = make_forward(COMMIT, self.read)
        self.rows.append({"id": "BR-B-SHARED-05"})
        path = "business-radar/bronze/shared/capture_schema_v6.sql"
        self.files[path] = b"-- synthetic candidate v6\n"
        self.rows.append(
            {
                "id": "BR-B-SHARED-06",
                "path": path,
                "status": "TEST_ONLY",
                "depends_on": ["BR-B-SHARED-05"],
                "sha256": digest(self.files[path]),
            }
        )
        self.assertEqual(rehearsal_forward(COMMIT, self.read), baseline)
        with self.assertRaisesRegex(ValueError, "Shared Bronze migration identity"):
            make_forward(COMMIT, self.read)
        self.files[path] += b"-- drift"
        with self.assertRaisesRegex(ValueError, "Unverified v6 TEST successor"):
            rehearsal_forward(COMMIT, self.read)
        self.files[path] = b"-- synthetic candidate v6\n"
        path7 = "business-radar/bronze/shared/capture_schema_v7.sql"
        self.files[path7] = b"-- synthetic candidate v7\n"
        self.rows.append(
            {
                "id": "BR-B-SHARED-07",
                "path": path7,
                "status": "TEST_ONLY",
                "depends_on": ["BR-B-SHARED-06"],
                "sha256": digest(self.files[path7]),
            }
        )
        self.assertEqual(rehearsal_forward(COMMIT, self.read), baseline)
        with self.assertRaisesRegex(ValueError, "Shared Bronze migration identity"):
            make_forward(COMMIT, self.read)
        self.files[path7] += b"-- drift"
        with self.assertRaisesRegex(ValueError, "Unverified v7 TEST successor"):
            rehearsal_forward(COMMIT, self.read)
        self.files[path7] = b"-- synthetic candidate v7\n"
        path8 = "business-radar/bronze/shared/capture_schema_v8.sql"
        self.files[path8] = b"-- synthetic candidate v8\n"
        self.rows.append(
            {
                "id": "BR-B-SHARED-08",
                "path": path8,
                "status": "TEST_ONLY",
                "depends_on": ["BR-B-SHARED-07"],
                "sha256": digest(self.files[path8]),
            }
        )
        self.assertEqual(rehearsal_forward(COMMIT, self.read), baseline)
        with self.assertRaisesRegex(ValueError, "Shared Bronze migration identity"):
            make_forward(COMMIT, self.read)
        self.files[path8] += b"-- drift"
        with self.assertRaisesRegex(ValueError, "Unverified v8 TEST successor"):
            rehearsal_forward(COMMIT, self.read)
        self.files[path8] = b"-- synthetic candidate v8\n"
        self.rows[-1]["depends_on"] = ["BR-B-SHARED-06"]
        with self.assertRaisesRegex(ValueError, "Unverified v8 TEST successor"):
            rehearsal_forward(COMMIT, self.read)
        self.rows[-1]["depends_on"] = ["BR-B-SHARED-07"]
        self.rows.append({"id": "BR-B-SHARED-09"})
        with self.assertRaisesRegex(ValueError, "Shared Bronze migration identity"):
            rehearsal_forward(COMMIT, self.read)
