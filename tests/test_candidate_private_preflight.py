import base64
import hashlib
import json
import unittest

from scripts.candidate_private_preflight import (
    CANDIDATES,
    FILES,
    check_origin,
    read_file,
    verify_candidate,
)
from scripts.deploy_bls_cutover import PUBLIC
from scripts.release_packages import require_package

PRIVATE = "a" * 40


class CandidatePreflightTests(unittest.TestCase):
    def setUp(self):
        self.data = {name: name.encode() for name in FILES}
        self.manifest = {
            "schema_version": 1,
            "package": "DOL",
            "scope": "TEST_REHEARSED_CANDIDATE",
            "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in self.data.items()},
        }

    def read(self, package, private, name):
        self.assertEqual(private, PRIVATE)
        if name == "manifest.json":
            return json.dumps(self.manifest).encode()
        return self.data[name]

    def test_exact_package_and_digest(self):
        self.assertRegex(verify_candidate("DOL", PRIVATE, self.read), r"^[a-f0-9]{64}$")
        self.data["forward.sql"] = b"changed"
        with self.assertRaises(ValueError):
            verify_candidate("DOL", PRIVATE, self.read)

    def test_cross_package_and_wrong_scope(self):
        with self.assertRaises(ValueError):
            verify_candidate("TREASURY", PRIVATE, self.read)
        self.manifest["scope"] = "PRODUCTION_AUTHORIZED"
        with self.assertRaises(ValueError):
            verify_candidate("DOL", PRIVATE, self.read)

    def test_no_production_executor_admission(self):
        admitted = {
            "SHARED_FINALIZER",
            "TREASURY",
            "DOL",
            "SEC_STAGE",
            "SEC_RUNTIME_STAGE",
            "EODHD_STAGE",
            "P07_DISPATCH_GLOBAL_MANIFEST",
            "P07_SOURCE_LOCAL_BUSY",
            "P05_TREASURY_HOLIDAY",
        }
        for package in CANDIDATES.keys() - admitted:
            with self.subTest(package=package):
                with self.assertRaises(ValueError):
                    require_package(package)

    def test_legacy_treasury_preflight_cannot_select_public_core(self):
        env = {
            "GITHUB_SHA": PRIVATE,
            "BR_RELEASE_PACKAGE": "TREASURY",
            "GITHUB_REPOSITORY": PUBLIC,
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_ACTOR": PUBLIC.split("/")[0],
            "GITHUB_RUN_ATTEMPT": "1",
            "BR_RELEASE_MODE": "preflight",
        }
        with self.assertRaises(ValueError):
            check_origin(env)
        self.assertEqual(require_package("TREASURY"), "TREASURY")

    def test_legacy_dol_preflight_cannot_select_qualified_activation(self):
        env = {
            "GITHUB_SHA": PRIVATE,
            "BR_RELEASE_PACKAGE": "DOL",
            "GITHUB_REPOSITORY": PUBLIC,
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_ACTOR": PUBLIC.split("/")[0],
            "GITHUB_RUN_ATTEMPT": "1",
            "BR_RELEASE_MODE": "preflight",
        }
        with self.assertRaises(ValueError):
            check_origin(env)
        self.assertEqual(require_package("DOL"), "DOL")

    def test_sec_stage_fixed_scope_and_schema_only_package(self):
        self.manifest["package"] = "SEC_STAGE"
        self.manifest["scope"] = "SEC_DISABLED_SCHEMA_STAGE_CANDIDATE_V1"
        self.assertRegex(verify_candidate("SEC_STAGE", PRIVATE, self.read), r"^[a-f0-9]{64}$")
        self.manifest["scope"] = "TEST_REHEARSED_CANDIDATE"
        with self.assertRaises(ValueError):
            verify_candidate("SEC_STAGE", PRIVATE, self.read)
        self.assertEqual(require_package("SEC_STAGE"), "SEC_STAGE")

    def test_sec_stage_fixed_private_path(self):
        path = "releases/packages/sec-stage/staging-v1/manifest.json"

        def fetch(endpoint):
            self.assertEqual(endpoint, f"contents/{path}?ref={PRIVATE}")
            return {
                "type": "file",
                "path": path,
                "encoding": "base64",
                "size": 1,
                "content": "eA==",
            }

        self.assertEqual(read_file("SEC_STAGE", PRIVATE, "manifest.json", fetch), b"x")

    def test_p07_manifest_protected_admission(self):
        package = "P07_DISPATCH_GLOBAL_MANIFEST"
        self.manifest["package"] = package
        self.manifest["scope"] = "CATALOG_REHEARSED_CANDIDATE"
        self.assertRegex(verify_candidate(package, PRIVATE, self.read), r"^[a-f0-9]{64}$")
        self.manifest["scope"] = "TEST_REHEARSED_CANDIDATE"
        with self.assertRaises(ValueError):
            verify_candidate(package, PRIVATE, self.read)
        self.assertEqual(require_package(package), package)
        env = {
            "GITHUB_SHA": PRIVATE,
            "BR_RELEASE_PACKAGE": package,
            "GITHUB_REPOSITORY": PUBLIC,
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_ACTOR": PUBLIC.split("/")[0],
            "GITHUB_RUN_ATTEMPT": "1",
            "BR_RELEASE_MODE": "preflight",
        }
        for mode in ("preflight", "verify", "deploy"):
            env["BR_RELEASE_MODE"] = mode
            with self.assertRaises(ValueError):
                check_origin(env)

    def test_fixed_private_path(self):
        path = "releases/packages/dol/candidate-v1/forward.sql"
        raw = b"test"

        def fetch(endpoint):
            self.assertEqual(endpoint, f"contents/{path}?ref={PRIVATE}")
            return {
                "type": "file",
                "path": path,
                "encoding": "base64",
                "size": len(raw),
                "content": base64.b64encode(raw).decode(),
            }

        self.assertEqual(read_file("DOL", PRIVATE, "forward.sql", fetch), raw)
        for package, filename in (("../DOL", "forward.sql"), ("DOL", "../forward.sql")):
            with self.assertRaises(ValueError):
                read_file(package, PRIVATE, filename, fetch)


if __name__ == "__main__":
    unittest.main()
