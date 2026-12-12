import hashlib
import unittest

from scripts.patch_bls_worker import CONTEXT, IDENTITY, LEGACY, REPLACEMENT, SUFFIX, patch_worker


def digest(value):
    return hashlib.sha256(value).hexdigest()


BASE = (IDENTITY + "\nBEGIN\n " + CONTEXT + LEGACY + SUFFIX + "\n END\n").encode()


class BLSWorkerPatchTests(unittest.TestCase):
    def test_exact_change_and_determinism(self):
        actual = patch_worker(BASE, digest(BASE))
        self.assertEqual(actual, BASE.replace(LEGACY.encode(), REPLACEMENT.encode()))
        self.assertEqual(actual.replace(REPLACEMENT.encode(), LEGACY.encode()), BASE)
        self.assertEqual(actual, patch_worker(BASE, digest(BASE)))

    def test_drift(self):
        with self.assertRaises(ValueError):
            patch_worker(BASE + b"\n", digest(BASE))

    def test_wrong_identity(self):
        value = BASE.replace(IDENTITY.encode(), b"CREATE FUNCTION other()")
        with self.assertRaises(ValueError):
            patch_worker(value, digest(value))

    def test_duplicate_expression(self):
        value = BASE + LEGACY.encode()
        with self.assertRaises(ValueError):
            patch_worker(value, digest(value))

    def test_wrong_context(self):
        value = BASE.replace(b"timeout_milliseconds:=15000", b"timeout_milliseconds:=1000")
        with self.assertRaises(ValueError):
            patch_worker(value, digest(value))

    def test_already_patched(self):
        value = BASE.replace(LEGACY.encode(), REPLACEMENT.encode())
        with self.assertRaises(ValueError):
            patch_worker(value, digest(value))
