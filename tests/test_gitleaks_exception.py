"""Only exact historical scanner fingerprints are accepted."""

import tempfile
import unittest
from pathlib import Path

from scripts.check_gitleaks_exception import REVIEWED, valid_ignore


class ExactHistoricalExceptionTests(unittest.TestCase):
    def test_exact_bytes_only(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / ".gitleaksignore"
            self.assertFalse(valid_ignore(path))
            exact = (REVIEWED + "\n").encode("ascii")
            path.write_bytes(exact)
            self.assertTrue(valid_ignore(path))
            for invalid in (
                exact + b"\n",
                exact[:-1],
                exact + b"generic-api-key\n",
                exact.replace(b"generic-api-key:33", b"generic-api-key:34"),
            ):
                with self.subTest(invalid=invalid):
                    path.write_bytes(invalid)
                    self.assertFalse(valid_ignore(path))
            path.write_bytes(exact)
            link = Path(root) / "link"
            link.symlink_to(path)
            self.assertFalse(valid_ignore(link))
