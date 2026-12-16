"""Offline codec admission must fail closed on partial and changed files."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.check_eodhd_codec import ARTIFACTS, validate_codec
from scripts.repository_layout import application_source_paths


class EodhdCodecGateTest(unittest.TestCase):
    def test_absence_and_partial_closure(self):
        self.assertEqual(validate_codec([]), [])
        self.assertEqual(
            validate_codec([next(iter(ARTIFACTS))]), ["Incomplete EODHD codec closure"]
        )

    def test_only_exact_codec_paths_are_outside_sql_ledger(self):
        codec = next(iter(ARTIFACTS))
        other = "business-radar/bronze/market-data/eodhd/other.mjs"
        sql = "business-radar/bronze/market-data/eodhd/example.sql"
        self.assertEqual(
            application_source_paths({codec, other, sql}) - ARTIFACTS.keys(), {other, sql}
        )

    def test_changed_artifact_never_executes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for path in ARTIFACTS:
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("changed")
            with patch("scripts.check_eodhd_codec.subprocess.run") as run:
                self.assertEqual(
                    validate_codec(ARTIFACTS, root), ["Exact EODHD codec identity mismatch"]
                )
                run.assert_not_called()
