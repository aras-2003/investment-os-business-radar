import io
import json
import subprocess
import unittest
import zipfile
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from unittest.mock import patch
from urllib.error import HTTPError

from scripts.deploy_dol_edge import multipart
from scripts.deploy_treasury_edge import main
from scripts.release_packages import execute_package, verify_artifact
from scripts.qualify_treasury_edge_api import preflight, qualify
from scripts.treasury_edge_release import (
    CANDIDATE_SHA256,
    ENTRYPOINT,
    REVIEWS,
    SCOPE,
    SLUG,
    SOURCE,
    TEST_SLUG,
    prepare,
    validate_evidence,
)

PROJECT = "x" * 20
COMMIT = "a" * 40


def synthetic_bundle():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name in SOURCE:
            archive.writestr(name, name)
    return stream.getvalue()


class TreasuryEdgeReleaseTests(unittest.TestCase):
    def test_exact_hosted_sources(self):
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        bundle = prepare(commit)
        self.assertEqual(bundle, prepare(commit))
        with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
            self.assertEqual(set(archive.namelist()), set(SOURCE))
        with self.assertRaises(ValueError):
            prepare(COMMIT, lambda *args: b"changed")

    def test_multipart_profile(self):
        raw, content_type = multipart(synthetic_bundle(), TEST_SLUG)
        message = BytesParser(policy=policy.default).parsebytes(
            ("Content-Type: " + content_type + "\r\nMIME-Version: 1.0\r\n\r\n").encode() + raw
        )
        parts = list(message.iter_parts())
        self.assertEqual(len(parts), 3)
        metadata = json.loads(parts[0].get_payload(decode=True))
        self.assertEqual(metadata["entrypoint_path"], ENTRYPOINT)
        self.assertIs(metadata["verify_jwt"], True)
        self.assertNotIn("import_map_path", metadata)
        self.assertEqual({part.get_filename() for part in parts[1:]}, set(SOURCE))
        with self.assertRaises(ValueError):
            multipart(synthetic_bundle(), "arbitrary")

    def test_qualification_checks_original_and_cleanup(self):
        record = {
            "scope": "TREASURY_EDGE_TEST_TARGET_ONLY",
            "test_project_ref": PROJECT,
            "candidate_sha256": CANDIDATE_SHA256,
            "existing_worker_slug": SLUG,
            "existing_bundle_sha256": "b" * 64,
            "production_changes": False,
        }
        row = {
            "slug": SLUG,
            "status": "ACTIVE",
            "verify_jwt": True,
            "version": 1,
            "ezbr_sha256": "b" * 64,
        }
        temporary = row | {"slug": TEST_SLUG, "ezbr_sha256": "c" * 64}
        calls = []

        def call(url, **kwargs):
            calls.append((url, kwargs))
            if len(calls) in {2, 8}:
                raise HTTPError(url, 404, "absent", {}, None)
            if len(calls) == 3:
                return 201, temporary
            if len(calls) == 5:
                raise HTTPError(url, 401, "unauthorized", {}, None)
            if len(calls) == 7:
                self.assertEqual(kwargs["method"], "DELETE")
                return 204, None
            return 200, row if len(calls) in {1, 9} else temporary

        self.assertEqual(
            qualify(COMMIT, PROJECT, "synthetic-token", record, call, lambda _: synthetic_bundle()),
            "c" * 64,
        )
        self.assertEqual(len(calls), 9)
        with self.assertRaises(ValueError):
            qualify(COMMIT, "y" * 20, "synthetic-token", record, call, lambda _: synthetic_bundle())
        self.assertEqual(len(calls), 9)

    def test_preflight_has_no_write(self):
        record = {
            "scope": "TREASURY_EDGE_TEST_TARGET_ONLY",
            "test_project_ref": PROJECT,
            "candidate_sha256": CANDIDATE_SHA256,
            "existing_worker_slug": SLUG,
            "existing_bundle_sha256": "b" * 64,
            "production_changes": False,
        }
        calls = []

        def call(url, **kwargs):
            calls.append(url)
            self.assertEqual(kwargs.get("method", "GET"), "GET")
            if url.endswith("/" + TEST_SLUG):
                raise HTTPError(url, 404, "absent", {}, None)
            return 200, {
                "slug": SLUG,
                "status": "ACTIVE",
                "verify_jwt": True,
                "version": 1,
                "ezbr_sha256": "b" * 64,
            }

        preflight(COMMIT, PROJECT, "synthetic-token", record, call, lambda _: synthetic_bundle())
        self.assertEqual(len(calls), 2)
        with self.assertRaises(ValueError):
            preflight(COMMIT, "y" * 20, "synthetic-token", record, call)
        self.assertEqual(len(calls), 2)

    def test_release_requires_actual_qualification(self):
        now = datetime.now(timezone.utc)
        record = {
            "scope": SCOPE,
            "commit": COMMIT,
            "candidate_sha256": CANDIDATE_SHA256,
            "test_candidate_sha256": CANDIDATE_SHA256,
            "project_ref": PROJECT,
            "activation_allowed": False,
            "management_api_test_status": "PASS",
            "reviewed_at": now.isoformat(),
            "reviews": dict.fromkeys(REVIEWS, "synthetic"),
            "rulesets": {},
        }
        validate_evidence(record, COMMIT, CANDIDATE_SHA256, now)
        for change in (
            {"management_api_test_status": "NOT_PERFORMED"},
            {"activation_allowed": True},
            {"test_candidate_sha256": "c" * 64},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_evidence(record | change, COMMIT, CANDIDATE_SHA256, now)

    def test_no_write_without_approval(self):
        with (
            patch.dict("os.environ", {"BR_RELEASE_PACKAGE": "TREASURY_EDGE"}, clear=True),
            patch("scripts.deploy_treasury_edge.protection_main", return_value=1),
            patch("scripts.deploy_treasury_edge.deploy") as deploy,
        ):
            self.assertEqual(main(), 1)
            deploy.assert_not_called()

    def test_protected_dispatch(self):
        with (
            patch("scripts.treasury_edge_release.verify_main") as ci,
            patch("scripts.treasury_edge_release.prepare"),
        ):
            self.assertEqual(
                verify_artifact("TREASURY_EDGE", "owner/repo", COMMIT, "1"),
                CANDIDATE_SHA256,
            )
            ci.assert_called_once_with("owner/repo", COMMIT, "1")
        with patch("scripts.deploy_treasury_edge.main", return_value=0) as execute:
            self.assertEqual(execute_package("TREASURY_EDGE"), 0)
            execute.assert_called_once_with()
