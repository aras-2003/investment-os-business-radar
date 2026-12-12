import io
import json
import unittest
import zipfile

from scripts.build_nbp_cutover import SOURCES, make_candidate
from scripts.release_evidence import digest

COMMIT = "a" * 40


def source(commit, path):
    if commit != COMMIT or path not in SOURCES:
        raise ValueError("Unexpected source")
    return f"-- {path}\n".encode()


class NbpCutoverBundleTests(unittest.TestCase):
    def test_exact_commit_determinism_and_contents(self):
        raw = make_candidate(COMMIT, source)
        self.assertEqual(raw, make_candidate(COMMIT, source))
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            self.assertEqual(set(archive.namelist()), {"manifest.json", "forward.sql", "rollback.sql"})
            manifest = json.loads(archive.read("manifest.json"))
            forward = archive.read("forward.sql")
            rollback = archive.read("rollback.sql")
            self.assertEqual(manifest["commit"], COMMIT)
            self.assertEqual(manifest["scope"], "NBP_CUTOVER_CANDIDATE_NOT_AUTHORIZED")
            self.assertEqual(manifest["sources"], {p: digest(source(COMMIT, p)) for p in SOURCES})
            self.assertEqual(manifest["files"]["forward.sql"], digest(forward))
            self.assertEqual(manifest["files"]["rollback.sql"], digest(rollback))
            self.assertEqual(len(SOURCES), 10)
            positions = [forward.index(source(COMMIT, path)) for path in SOURCES]
            self.assertEqual(positions, sorted(positions))
            self.assertTrue(forward.startswith(b"BEGIN;"))
            self.assertTrue(forward.endswith(b"COMMIT;\n"))
            self.assertTrue(rollback.startswith(b"BEGIN;"))
            self.assertTrue(rollback.endswith(b"COMMIT;\n"))
            self.assertIn(b"NBP_LEGACY_DRIFT", forward)
            self.assertIn(b"NBP_ROLLBACK_DRIFT", rollback)
            self.assertNotIn(b"CASCADE", rollback)

    def test_invalid_identity_and_empty_source(self):
        with self.assertRaises(ValueError):
            make_candidate("main", source)
        with self.assertRaises(ValueError):
            make_candidate(COMMIT, lambda commit, path: b"")

    def test_byte_change_changes_candidate(self):
        changed = make_candidate(COMMIT, lambda commit, path: source(commit, path) + b"-- changed\n")
        self.assertNotEqual(changed, make_candidate(COMMIT, source))
