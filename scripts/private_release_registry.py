"""Read reviewed evidence from a bounded private Git snapshot, never execute it."""

import base64
import json

from scripts.deploy_bls_cutover import PRIVATE, private_api
from scripts.release_evidence import SHA
from scripts.release_packages import require_package, unwrap_evidence

BRANCH = "release-evidence"
MAX_EVIDENCE_BYTES = 64 * 1024


def read_envelope(package, fetch=private_api):
    require_package(package)
    repo = fetch("")
    branch = fetch(f"branches/{BRANCH}")
    revision = branch.get("commit", {}).get("sha", "")
    if (
        repo.get("full_name") != PRIVATE
        or repo.get("private") is not True
        or branch.get("name") != BRANCH
        or not SHA.fullmatch(revision)
    ):
        raise ValueError("Invalid private registry identity")
    path = f"releases/evidence/{package.lower()}/current.json"
    row = fetch(f"contents/{path}?ref={revision}")
    if (
        row.get("type") != "file"
        or row.get("path") != path
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= MAX_EVIDENCE_BYTES
        or not isinstance(row.get("content"), str)
        or len(row["content"]) > 2 * MAX_EVIDENCE_BYTES
    ):
        raise ValueError("Unexpected registry record")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("Registry record size mismatch")
    document = json.loads(raw)
    evidence = document["evidence"]
    envelope = raw.decode("utf-8")
    unwrap_evidence(envelope, package, evidence["commit"], evidence["candidate_sha256"])
    return envelope


def prepare_evidence(environ, package, fetch=private_api):
    source = environ.get("BR_RELEASE_EVIDENCE_SOURCE", "secret")
    if source == "secret":
        return
    if source != "private_git":
        raise ValueError("Unknown evidence source")
    # No fallback to a stale secret when the private registry was selected.
    environ["BR_RELEASE_EVIDENCE"] = read_envelope(package, fetch)
