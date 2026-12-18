"""Claim-only Edge protected deployment, with synthetic payloads and mocked API."""

import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from pglast import parse_sql

from scripts import eodhd_edge_release as edge
from scripts.release_packages import require_package


def error(code):
    return HTTPError("https://example.invalid", code, "", {}, None)


class EodhdEdgeReleaseTests(unittest.TestCase):
    def setUp(self):
        self.payload = {"index.ts": b"synthetic", "capture_response_v1.mjs": b"synthetic helper"}
        self.pins = {name: edge.digest(raw) for name, raw in self.payload.items()}
        self.row = {
            "slug": edge.SLUG,
            "status": "ACTIVE",
            "verify_jwt": True,
            "version": 1,
            "ezbr_sha256": "a" * 64,
        }

    def test_exact_package_and_multipart(self):
        self.assertEqual(require_package(edge.PACKAGE), edge.PACKAGE)
        with patch.object(edge, "SOURCE", self.pins):
            files = edge.source_files(
                {"source_files": {name: raw.decode() for name, raw in self.payload.items()}}
            )
            data, kind = edge.multipart(files)
            self.assertIn(b'"verify_jwt": true', data)
            self.assertIn(b'filename="index.ts"', data)
            self.assertIn(b'filename="capture_response_v1.mjs"', data)
            self.assertTrue(kind.startswith("multipart/form-data;"))
            with self.assertRaises(ValueError):
                edge.multipart(files | {"index.ts": b"drift"})

    def test_first_deploy_requires_absence_and_readback(self):
        with patch.object(edge, "SOURCE", self.pins):
            run = Mock(side_effect=[error(404), (201, self.row), (200, self.row), error(401)])
            guard = Mock()
            self.assertEqual(
                edge.deploy("x" * 20, self.payload, "synthetic", call=run, before_write=guard),
                "a" * 64,
            )
            self.assertEqual(run.call_count, 4)
            guard.assert_called_once()
            self.assertEqual(run.call_args_list[1].kwargs["method"], "POST")
            run = Mock(return_value=(200, self.row))
            guard = Mock()
            with self.assertRaises(ValueError):
                edge.deploy("x" * 20, self.payload, "synthetic", call=run, before_write=guard)
            guard.assert_not_called()
            self.assertEqual(run.call_count, 1)

    def test_drift_no_retry(self):
        with patch.object(edge, "SOURCE", self.pins):
            run = Mock(side_effect=[error(404), (201, self.row), (200, self.row | {"version": 2})])
            with self.assertRaises(ValueError):
                edge.deploy(
                    "x" * 20, self.payload, "synthetic", call=run, before_write=lambda: None
                )
            self.assertEqual(run.call_count, 3)

    def test_read_only_baseline_pins(self):
        e = dict.fromkeys(
            ("cron_sha256", "masked_stage_sha256", "private_schema_sha256", "preserved_sha256"),
            "a" * 64,
        )
        e["bridge_receipt"] = {"fingerprint": "b" * 64}
        sql = edge.baseline(e)
        parse_sql(sql)
        self.assertTrue(sql.startswith("BEGIN READ ONLY;"))
        self.assertIn("P01_RUNTIME_NOT_IDLE", sql)
        self.assertIn("P01_EDGE_BASELINE_DRIFT", sql)
        with self.assertRaises(ValueError):
            edge.baseline(e | {"cron_sha256": "bad"})
