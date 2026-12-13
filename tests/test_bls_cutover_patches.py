import unittest

from scripts.bls_cutover_patches import PATCHES, patch_definition


class BlsCutoverPatchTests(unittest.TestCase):
    def baseline(self, name):
        return (
            f"CREATE OR REPLACE FUNCTION radar_runtime.{name}()\n"
            + "\n".join(anchor for anchor, _ in PATCHES[name])
        )

    def test_exact_anchors(self):
        for name, pairs in PATCHES.items():
            with self.subTest(name=name):
                original = self.baseline(name)
                candidate = patch_definition(name, original)
                for _, replacement in pairs:
                    self.assertIn(replacement, candidate)
                with self.assertRaises(ValueError):
                    patch_definition(name, candidate)

    def test_missing_duplicate_and_privilege(self):
        for name, pairs in PATCHES.items():
            original = self.baseline(name)
            anchor = pairs[0][0]
            for broken in (
                original.replace(anchor, "missing"),
                original + anchor,
                original.replace("()\n", "()\nSECURITY DEFINER\n", 1),
            ):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    patch_definition(name, broken)
