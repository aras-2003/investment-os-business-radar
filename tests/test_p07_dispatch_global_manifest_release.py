import unittest

from scripts.p07_dispatch_global_manifest_release import read_only_baseline, transaction_body


class DispatchManifestReleaseTests(unittest.TestCase):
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
