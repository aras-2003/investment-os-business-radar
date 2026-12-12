import base64
import json
import unittest
from unittest.mock import patch

from scripts.bls_history_replay import SPEC, candidate_digest, load_captures
from scripts.bls_history_replay_sql import expected_rows, replay_sql
from scripts.release_evidence import digest
from tests.test_bls_history_candidate import captures

COMMIT = "a" * 40


class BLSHistoryReplayTests(unittest.TestCase):
    def test_candidate_digest_changes_with_committed_source(self):
        def read(commit, path):
            return path.encode()

        before = candidate_digest(COMMIT, read)
        self.assertNotEqual(
            before, candidate_digest(COMMIT, lambda commit, path: read(commit, path) + b"x")
        )

    def test_insert_only_and_guards(self):
        rows = captures()
        sql = replay_sql(rows, "b" * 64)
        self.assertIn("ON CONFLICT (source_profile,body_sha256) DO NOTHING", sql)
        self.assertIn("BLS_HISTORY_TARGET_DRIFT", sql)
        self.assertIn("BLS_HISTORY_READBACK_MISMATCH", sql)
        self.assertNotIn("DO UPDATE", sql)
        self.assertTrue(sql.endswith("COMMIT;\n"))
        for h, _, _ in expected_rows(rows):
            self.assertIn(h, sql)
        with self.assertRaises(ValueError):
            replay_sql(rows, "invalid")

    def test_private_manifest_exact_hashes_and_reject_tamper(self):
        from pathlib import Path

        from scripts.bls_history_candidate import URL, request_plan
        from scripts.bls_history_replay import PREFIX
        from scripts.deploy_bls_cutover import PRIVATE

        spec = json.loads(Path(SPEC).read_text())
        fixtures = captures()
        manifest = {
            "schema_version": 1,
            "scope": spec["scope"],
            "source_url": URL,
            "point_in_time": False,
            "canonical_ingest_authorized": False,
            "response_encoding": "pg_net decoded UTF-8 content, no wire compression",
            "rows": [],
        }
        files = {}
        for expected, (raw, stamp), plan in zip(
            spec["captures"], fixtures, request_plan(), strict=True
        ):
            expected.update(bytes=len(raw), sha256=digest(raw))
            name = f"capture-{expected['id']}.json"
            files[PREFIX + name] = raw
            manifest["rows"].append(
                {
                    "id": expected["id"],
                    "body_path": PREFIX + name,
                    "request": plan,
                    "status_code": 200,
                    "content_type": "application/json",
                    "timed_out": False,
                    "error_msg": None,
                    "created": spec["retrieved_at"],
                    "requested_at": spec["requested_at"],
                    "size": len(raw),
                    "sha256": digest(raw),
                }
            )
        files[PREFIX + "capture-manifest.json"] = json.dumps(manifest).encode()

        def fetch(suffix):
            if not suffix:
                return {"full_name": PRIVATE, "private": True}
            path = suffix.removeprefix("contents/").split("?")[0]
            raw = files[path]
            return {
                "type": "file",
                "path": path,
                "encoding": "base64",
                "size": len(raw),
                "content": base64.b64encode(raw).decode(),
            }

        self.assertEqual(len(load_captures(spec, fetch)[1]["observations"]), 968)
        files[PREFIX + "capture-24.json"] += b" "
        with self.assertRaises(ValueError):
            load_captures(spec, fetch)

    def test_package_dispatch(self):
        from scripts.release_packages import execute_package, verify_artifact

        with patch("scripts.bls_history_replay.verify", return_value="b" * 64):
            self.assertEqual(verify_artifact("BLS_HISTORY", "owner/repo", COMMIT, "1"), "b" * 64)
        with patch("scripts.deploy_bls_history.main", return_value=0):
            self.assertEqual(execute_package("BLS_HISTORY"), 0)
