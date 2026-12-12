import hashlib
import io
import json
import unittest
import zipfile
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from unittest.mock import patch
from urllib.error import HTTPError

from scripts.deploy_dol_edge import deploy, multipart, validate_metadata
from scripts.dol_edge_release import (
    CANDIDATE_SHA256,
    FILES,
    PACKAGE,
    REVIEWS,
    SLUG,
    SOURCE,
    TEST_SLUG,
    prepare,
    validate_evidence,
)
from scripts.qualify_dol_edge_api import qualify
from scripts.release_packages import execute_package, verify_artifact

COMMIT = "a" * 40
PROJECT = "x" * 20


def source_bundle(extra=None):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name in (*SOURCE, "worker_config.ts"):
            archive.writestr(name, name.encode())
        if extra:
            archive.writestr(extra, b"unexpected")
    return stream.getvalue()


class DolEdgeTests(unittest.TestCase):
    def test_pinned_sources_only(self):
        files = {name: name.encode() for name in FILES}
        manifest = {
            "schema_version": 1,
            "package": PACKAGE,
            "scope": "SIGNED_HOSTED_TEST_SOURCE_BUNDLE",
            "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()},
        }
        files["manifest.json"] = json.dumps(manifest).encode()

        def read(private, name):
            self.assertEqual(private, COMMIT)
            return files[name]

        with self.assertRaises(ValueError):
            prepare(COMMIT, PROJECT, read)
        with patch(
            "scripts.dol_edge_release.CANDIDATE_SHA256",
            hashlib.sha256(files["manifest.json"]).hexdigest(),
        ):
            raw = prepare(COMMIT, PROJECT, read)
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                self.assertEqual(
                    set(archive.namelist()),
                    {"index.ts", "pdf_parser.ts", "deno.json", "deno.lock", "worker_config.ts"},
                )
                self.assertIn(PROJECT.encode(), archive.read("worker_config.ts"))
            files["index.ts"] = b"changed"
            with self.assertRaises(ValueError):
                prepare(COMMIT, PROJECT, read)

    def test_transport_gate_requires_actual_management_api_test(self):
        now = datetime.now(timezone.utc)
        record = {
            "scope": "DOL_EDGE_TRANSPORT_PRODUCTION_RELEASE_V1",
            "commit": COMMIT,
            "candidate_sha256": CANDIDATE_SHA256,
            "private_commit": COMMIT,
            "project_ref": PROJECT,
            "activation_allowed": False,
            "reviewed_at": now.isoformat(),
            "reviews": dict.fromkeys(REVIEWS, "test-reference"),
            "rulesets": {},
            "management_api_test_status": "NOT_PERFORMED",
        }
        with self.assertRaises(ValueError):
            validate_evidence(record, COMMIT, CANDIDATE_SHA256, now)
        record["management_api_test_status"] = "PASS"
        validate_evidence(record, COMMIT, CANDIDATE_SHA256, now)
        record["activation_allowed"] = True
        with self.assertRaises(ValueError):
            validate_evidence(record, COMMIT, CANDIDATE_SHA256, now)

    def test_exact_dispatch(self):
        with patch("scripts.dol_edge_release.verify_main") as ci:
            self.assertEqual(verify_artifact(PACKAGE, "owner/repo", COMMIT, "1"), CANDIDATE_SHA256)
            ci.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_dol_edge.main", return_value=0) as execute:
            self.assertEqual(execute_package(PACKAGE), 0)
            execute.assert_called_once_with()

    def test_first_deployment_and_unauthenticated_rejection(self):
        row = {
            "slug": SLUG,
            "status": "ACTIVE",
            "verify_jwt": True,
            "version": 1,
            "ezbr_sha256": "b" * 64,
        }
        calls = []

        def call(url, **kwargs):
            calls.append((url, kwargs))
            if len(calls) == 1:
                raise HTTPError(url, 404, "not found", {}, None)
            if len(calls) == 2:
                self.assertIn(b'"verify_jwt": true', kwargs["data"])
                return 201, row
            if len(calls) == 3:
                return 200, row
            self.assertNotIn("token", kwargs)
            raise HTTPError(url, 401, "unauthorized", {}, None)

        self.assertEqual(deploy(PROJECT, source_bundle(), "synthetic-token", call), "b" * 64)
        self.assertEqual(len(calls), 4)
        row["verify_jwt"] = False
        with self.assertRaises(ValueError):
            validate_metadata(row)

    def test_existing_function_not_overwritten(self):
        with self.assertRaises(ValueError):
            deploy(PROJECT, b"zip", "synthetic-token", lambda *a, **k: (200, {}))

    def test_test_qualification_target_and_cleanup(self):
        files = {name: name.encode() for name in FILES}
        files["test-evidence.json"] = json.dumps(
            {
                "scope": "DOL_SIGNED_HOSTED_TEST_COMMITTED",
                "test_project_id": PROJECT,
                "production_deployment": False,
                "jwt_verification": True,
            }
        ).encode()
        files["manifest.json"] = json.dumps(
            {
                "schema_version": 1,
                "package": PACKAGE,
                "scope": "SIGNED_HOSTED_TEST_SOURCE_BUNDLE",
                "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()},
            }
        ).encode()

        def read(private, name):
            return files[name]

        with patch(
            "scripts.dol_edge_release.CANDIDATE_SHA256",
            hashlib.sha256(files["manifest.json"]).hexdigest(),
        ):
            with self.assertRaises(ValueError):
                prepare(COMMIT, "y" * 20, read, qualification=True)
            bundle = prepare(COMMIT, PROJECT, read, qualification=True)
            with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
                config = archive.read("worker_config.ts")
                self.assertIn(b'"enabled":false', config)
                self.assertIn(TEST_SLUG.encode(), config)

        row = {
            "slug": TEST_SLUG,
            "status": "ACTIVE",
            "verify_jwt": True,
            "version": 1,
            "ezbr_sha256": "b" * 64,
        }
        calls = []

        def call(url, **kwargs):
            calls.append((url, kwargs))
            self.assertIn(TEST_SLUG, url)
            if len(calls) in {1, 7}:
                raise HTTPError(url, 404, "not found", {}, None)
            if len(calls) == 2:
                return 201, row
            if len(calls) == 4:
                raise HTTPError(url, 401, "unauthorized", {}, None)
            if len(calls) == 6:
                self.assertEqual(kwargs["method"], "DELETE")
                return 204, None
            return 200, row

        self.assertEqual(
            qualify(COMMIT, PROJECT, "synthetic-token", call, lambda *a, **k: bundle),
            "b" * 64,
        )
        self.assertEqual(len(calls), 7)

    def test_api_receives_separate_exact_source_files(self):
        raw, content_type = multipart(source_bundle(), TEST_SLUG)
        message = BytesParser(policy=policy.default).parsebytes(
            ("Content-Type: " + content_type + "\r\nMIME-Version: 1.0\r\n\r\n").encode() + raw
        )
        parts = list(message.iter_parts())
        self.assertEqual(len(parts), 6)
        self.assertEqual(parts[0].get_param("name", header="content-disposition"), "metadata")
        metadata = json.loads(parts[0].get_payload(decode=True))
        self.assertEqual(
            metadata,
            {
                "entrypoint_path": "index.ts",
                "import_map_path": "deno.json",
                "name": TEST_SLUG,
                "verify_jwt": True,
                "static_patterns": [],
            },
        )
        self.assertEqual(
            {
                part.get_filename(): part.get_payload(decode=True)
                for part in parts[1:]
                if part.get_param("name", header="content-disposition") == "file"
            },
            {name: name.encode() for name in (*SOURCE, "worker_config.ts")},
        )
        with self.assertRaises(ValueError):
            multipart(source_bundle("../unexpected.ts"), TEST_SLUG)
        with self.assertRaises(ValueError):
            multipart(b"invalid archive", TEST_SLUG)
