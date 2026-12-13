import base64
import unittest
from unittest.mock import patch

from scripts.deploy_dol_history import main
from scripts.dol_history_release_inputs import (
    ARCHIVE_COMMIT,
    MANIFEST,
    MANIFEST_COMMIT,
    candidate_digest,
    read_private,
)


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
