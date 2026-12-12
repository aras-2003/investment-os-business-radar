import json
import tempfile
import unittest
from pathlib import Path

from scripts.check_quality import allowed_bootstrap_path
from scripts.repository_layout import (
    LAYOUT_DOCS,
    application_source_paths,
    load_layout,
    validate_layout,
)


class RepositoryLayoutTests(unittest.TestCase):
    def test_exact_docs_only(self):
        for name in LAYOUT_DOCS:
            self.assertTrue(name.endswith("/README.md"))
            self.assertTrue(allowed_bootstrap_path(name))
        for name in (
            "business-radar/gold/model.py",
            "business-radar/silver/model.sql",
            "business-radar/bronze/unknown/README.md",
            "infrastructure/deployment/worker.sh",
        ):
            self.assertFalse(allowed_bootstrap_path(name))

    def test_inventory_and_source_boundary(self):
        tracked = set(LAYOUT_DOCS)
        self.assertEqual(validate_layout(tracked), [])
        extra = {
            "business-radar/bronze/nbp/transport_status_v1.sql",
            "business-radar/gold/model.py",
            "business-radar/gold/extra.md",
        }
        self.assertEqual(application_source_paths(tracked | extra), extra)

    def test_invalid_layout_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "layout.json"
            for directory in ("business-radar/../other", "business-radar/x.sql", "unknown/x"):
                layout = {
                    "schema_version": 1,
                    "scope": "DOCUMENTATION_ONLY",
                    "directories": {directory: {"status": "PLANNED", "purpose": "Test"}},
                }
                path.write_text(json.dumps(layout))
                with self.assertRaises(ValueError):
                    load_layout(path)

    def test_missing_and_modified_docs_rejected(self):
        name = "business-radar/silver/README.md"
        docs = {name: LAYOUT_DOCS[name]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertTrue(validate_layout(set(), root, docs))
            path = root / name
            path.parent.mkdir(parents=True)
            path.write_text("unreviewed content\n")
            self.assertTrue(validate_layout({name}, root, docs))
            path.write_text(docs[name])
            self.assertEqual(validate_layout({name}, root, docs), [])
