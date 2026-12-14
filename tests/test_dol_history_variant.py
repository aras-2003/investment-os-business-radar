"""Fail closed on altered package variant and historical ledger dependencies."""

import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.dol_history_variant import LEDGER, REGISTRY, VARIANT, validate_variant


class DOLVariantTests(unittest.TestCase):
    def read(self, _, path):
        return Path(path).read_bytes()

    def test_exact_tracked_variant(self):
        result = validate_variant("a" * 40, self.read)
        self.assertEqual(result["bronze"]["depends_on"], ["BR-B-SHARED-05"])
        self.assertEqual(result["silver"]["depends_on"], ["DOL_HISTORY_V1.BRONZE"])
        self.assertFalse(result["production_authorization"])

    def changed(self, path, change):
        document = copy.deepcopy(json.loads(Path(path).read_bytes()))
        change(document)
        return lambda commit, key: (
            json.dumps(document).encode() if key == path else self.read(commit, key)
        )

    def test_reject_incidental_etfiq_and_authority(self):
        for change in (
            lambda row: row["bronze"]["depends_on"].append("BR-B-SHARED-06"),
            lambda row: row.update(production_authorization=True),
            lambda row: row["silver"].update(max_rows=109),
        ):
            with self.assertRaisesRegex(ValueError, "VARIANT_CONTRACT"):
                validate_variant("a" * 40, self.changed(VARIANT, change))

    def test_reject_missing_baseline_or_historical_edge_rewrite(self):
        def remove_baseline(row):
            row["migrations"] = [
                x for x in row["migrations"] if x["id"] != "BR-B-SHARED-05"
            ]

        def rewrite_edge(row):
            next(
                x for x in row["migrations"] if x["id"] == "BR-S-DOL-HISTORY-01"
            )["depends_on"] = ["BR-B-SHARED-05"]

        for change in (remove_baseline, rewrite_edge):
            with self.assertRaisesRegex(ValueError, "VARIANT_(LEDGER|HISTORICAL_EDGE)"):
                validate_variant("a" * 40, self.changed(LEDGER, change))

    def test_reject_missing_process_and_render_drift(self):
        def remove_process(row):
            row["processes"] = [
                x for x in row["processes"] if x["id"] != "S.DOL.HISTORY.001"
            ]

        with self.assertRaisesRegex(ValueError, "VARIANT_REGISTRY"):
            validate_variant("a" * 40, self.changed(REGISTRY, remove_process))
        with (
            patch("scripts.dol_history_variant.extend_scope", return_value="wrong"),
            self.assertRaisesRegex(ValueError, "VARIANT_RENDER"),
        ):
            validate_variant("a" * 40, self.read)
