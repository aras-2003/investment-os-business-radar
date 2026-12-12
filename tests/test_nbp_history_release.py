import json
import unittest
from unittest.mock import patch

from scripts.nbp_history_release import EXPECTED, PATHS, candidate_digest, render
from scripts.release_packages import execute_package, verify_artifact

SHA = "a" * 40


class HistoryReleaseTests(unittest.TestCase):
    def test_candidate_exact_scope_and_commit(self):
        def read(commit, path):
            return path.encode()

        first = candidate_digest(SHA, read)
        self.assertNotEqual(first, candidate_digest("b" * 40, read))
        self.assertNotEqual(first, candidate_digest(SHA, lambda c, p: p.encode() + b"x"))
        self.assertEqual(len(EXPECTED), 11)
        with self.assertRaises(ValueError):
            candidate_digest("main", read)

    def test_data_encoded_not_executed(self):
        templates = dict(zip(PATHS, (b"SELECT '__PAYLOAD_HEX__';", b"SELECT '__MANIFEST_HEX__';")))
        data = [{"value": "'; DROP TABLE x; --"}]
        sql = render(SHA, data, data, lambda c, p: templates[p])
        self.assertNotIn("DROP TABLE", sql)
        expected = json.dumps(data, separators=(",", ":")).encode().hex()
        self.assertEqual(sql.count(expected), 2)
        with self.assertRaises(ValueError):
            render(SHA, data, data, lambda c, p: b"bad")

    def test_dispatch(self):
        with patch("scripts.nbp_history_release.verify", return_value="b" * 64) as verify:
            self.assertEqual(verify_artifact("NBP_HISTORY", "owner/repo", SHA, "1"), "b" * 64)
            verify.assert_called_once_with("owner/repo", SHA, "1")
        with patch("scripts.deploy_nbp_history.main", return_value=0) as execute:
            self.assertEqual(execute_package("NBP_HISTORY"), 0)
            execute.assert_called_once_with()
