import io
import json
import unittest
import zipfile

from scripts.build_nbp_cutover import SOURCES, make_candidate
from scripts.release_evidence import digest
from scripts.verify_nbp_cutover import validate_candidate_archive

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
            self.assertEqual(
                set(archive.namelist()), {"manifest.json", "forward.sql", "rollback.sql"}
            )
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
        changed = make_candidate(
            COMMIT, lambda commit, path: source(commit, path) + b"-- changed\n"
        )
        self.assertNotEqual(changed, make_candidate(COMMIT, source))


class NbpArtifactTests(unittest.TestCase):
    def setUp(self):
        self.inner = make_candidate(COMMIT, source)
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("nbp-cutover.zip", self.inner)
        self.raw = stream.getvalue()
        self.artifact = {
            "name": "nbp-cutover-candidate-123-1",
            "expired": False,
            "workflow_run": {"id": 123, "head_sha": COMMIT},
            "digest": "sha256:" + digest(self.raw),
        }

    def check(self, raw=None, expected=None):
        return validate_candidate_archive(
            self.raw if raw is None else raw,
            self.artifact,
            COMMIT,
            "123",
            1,
            self.inner if expected is None else expected,
        )

    def test_exact_archive(self):
        self.assertEqual(self.check(), digest(self.inner))

    def test_changed_bytes_and_wrong_candidate(self):
        with self.assertRaises(ValueError):
            self.check(raw=self.raw + b"bad")
        with self.assertRaises(ValueError):
            self.check(expected=b"other")

    def test_wrong_attempt_and_expiry(self):
        self.artifact["name"] = "nbp-cutover-candidate-123-2"
        with self.assertRaises(ValueError):
            self.check()
        self.artifact["name"] = "nbp-cutover-candidate-123-1"
        self.artifact["expired"] = True
        with self.assertRaises(ValueError):
            self.check()
