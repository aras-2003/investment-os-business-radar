import base64
import json
import unittest

from scripts.deploy_bls_cutover import PRIVATE
from scripts.private_release_registry import BRANCH, prepare_evidence, read_envelope

REVISION = "a" * 40
PUBLIC_SHA = "b" * 40
DIGEST = "c" * 64
PATH = "releases/evidence/nbp/current.json"
ENDPOINT = f"contents/{PATH}?ref={REVISION}"


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.document = {
            "schema_version": 1,
            "package": "NBP",
            "evidence": {
                "scope": "NBP_PRODUCTION_RELEASE_V1",
                "commit": PUBLIC_SHA,
                "candidate_sha256": DIGEST,
            },
        }
        self.calls = []
        self.rows = {
            "": {"full_name": PRIVATE, "private": True},
            f"branches/{BRANCH}": {"name": BRANCH, "commit": {"sha": REVISION}},
        }
        self.set_record(self.document)

    def set_record(self, document):
        raw = json.dumps(document).encode()
        self.rows[ENDPOINT] = {
            "type": "file",
            "path": PATH,
            "encoding": "base64",
            "size": len(raw),
            "content": base64.b64encode(raw).decode(),
        }

    def fetch(self, suffix):
        self.calls.append(suffix)
        return self.rows[suffix]

    def test_exact_private_snapshot_and_path(self):
        self.assertEqual(json.loads(read_envelope("NBP", self.fetch)), self.document)
        self.assertEqual(self.calls, ["", f"branches/{BRANCH}", ENDPOINT])

    def test_public_repo_and_wrong_branch_rejected(self):
        self.rows[""]["private"] = False
        with self.assertRaises(ValueError):
            read_envelope("NBP", self.fetch)
        self.rows[""]["private"] = True
        self.rows[f"branches/{BRANCH}"]["name"] = "main"
        with self.assertRaises(ValueError):
            read_envelope("NBP", self.fetch)

    def test_invalid_path_size_and_package(self):
        for changes in ({"path": "unreviewed.py"}, {"size": 1}, {"size": 65537}):
            self.set_record(self.document)
            self.rows[ENDPOINT].update(changes)
            with self.assertRaises(ValueError):
                read_envelope("NBP", self.fetch)
        self.set_record(self.document | {"package": "BLS"})
        with self.assertRaises(ValueError):
            read_envelope("NBP", self.fetch)
        with self.assertRaises(ValueError):
            read_envelope("../main", self.fetch)

    def test_source_selection_and_no_fallback(self):
        env = {"BR_RELEASE_EVIDENCE": "existing"}
        prepare_evidence(env, "NBP", self.fetch)
        self.assertEqual(self.calls, [])
        self.assertEqual(env["BR_RELEASE_EVIDENCE"], "existing")
        env["BR_RELEASE_EVIDENCE_SOURCE"] = "private_git"
        prepare_evidence(env, "NBP", self.fetch)
        self.assertEqual(json.loads(env["BR_RELEASE_EVIDENCE"]), self.document)
        self.rows.pop(ENDPOINT)
        with self.assertRaises(KeyError):
            prepare_evidence(env, "NBP", self.fetch)
        env["BR_RELEASE_EVIDENCE_SOURCE"] = "unknown"
        with self.assertRaises(ValueError):
            prepare_evidence(env, "NBP", self.fetch)
