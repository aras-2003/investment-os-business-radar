import io
import json
import unittest
import zipfile
from pathlib import Path

from scripts.build_bls_cutover import ATOM, BUILDER, PATCH, make_candidate
from scripts.patch_bls_worker import CONTEXT, IDENTITY, LEGACY, REPLACEMENT, SUFFIX
from scripts.release_evidence import digest

COMMIT = "a" * 40
BASE = (IDENTITY + "\nBEGIN\n " + CONTEXT + LEGACY + SUFFIX + "\n END\n").encode()


def source(commit, path):
    if commit != COMMIT:
        raise ValueError("Wrong commit")
    if path == ATOM:
        return b"-- synthetic atom\n"
    if path in (PATCH, BUILDER):
        return Path(path).read_bytes()
    raise ValueError("Unexpected path")


class BLSCutoverTests(unittest.TestCase):
    def test_exact_package_and_rollback(self):
        raw = make_candidate(COMMIT, BASE, digest(BASE), source)
        self.assertEqual(raw, make_candidate(COMMIT, BASE, digest(BASE), source))
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            self.assertEqual(
                set(archive.namelist()), {"manifest.json", "forward.sql", "rollback.sql"}
            )
            manifest = json.loads(archive.read("manifest.json"))
            forward = archive.read("forward.sql")
            rollback = archive.read("rollback.sql")
            self.assertEqual(manifest["commit"], COMMIT)
            self.assertEqual(manifest["baseline_sha256"], digest(BASE))
            candidate = BASE.replace(LEGACY.encode(), REPLACEMENT.encode())
            self.assertEqual(manifest["candidate_sha256"], digest(candidate))
            self.assertIn(candidate, forward)
            self.assertIn(BASE, rollback)
            self.assertNotIn(BASE, forward)
            self.assertEqual(manifest["files"]["forward.sql"], digest(forward))
            self.assertEqual(manifest["files"]["rollback.sql"], digest(rollback))
            for body in (forward, rollback):
                self.assertTrue(body.startswith(b"BEGIN;"))
                self.assertTrue(body.endswith(b"COMMIT;\n"))
                self.assertIn(b"BLS_PENDING_WORK", body)
                self.assertIn(b"BLS_DEFINITION_DRIFT", body)
                self.assertIn(b"BLS_SCHEDULER_DRIFT", body)
                self.assertNotIn(b"CASCADE", body)
            self.assertNotIn(b"DROP FUNCTION", rollback)

    def test_wrong_baseline(self):
        with self.assertRaises(ValueError):
            make_candidate(COMMIT, BASE, "0" * 64, source)

    def test_wrong_commit(self):
        with self.assertRaises(ValueError):
            make_candidate("main", BASE, digest(BASE), source)

    def test_changed_builder_or_patch(self):
        for changed in (BUILDER, PATCH):
            with self.assertRaises(ValueError):
                make_candidate(
                    COMMIT,
                    BASE,
                    digest(BASE),
                    lambda commit, path: b"changed" if path == changed else source(commit, path),
                )
