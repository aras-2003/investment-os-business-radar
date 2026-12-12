"""Immutable DOL Edge source identity and transport-only release contract."""

import base64
import io
import json
import re
import zipfile
from datetime import datetime

from scripts.deploy_bls_cutover import private_api
from scripts.release_evidence import SHA, digest, verify_main

PACKAGE = "DOL_EDGE"
SLUG = "br-dol-worker-v2"
CANDIDATE_SHA256 = "ac386c85e80b5a81f7508a364fa759a42081d37fefd9fd6f32114abe1847349c"
SOURCE = ("index.ts", "pdf_parser.ts", "deno.json", "deno.lock")
FILES = (*SOURCE, "test-evidence.json")
REVIEWS = {
    "signed_hosted_test",
    "management_api_test",
    "artifact_identity",
    "production_target",
    "transport_only",
}


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return CANDIDATE_SHA256


def read_file(private, name, fetch=private_api):
    if not SHA.fullmatch(private) or name not in (*FILES, "manifest.json"):
        raise ValueError("Invalid DOL Edge identity")
    path = f"releases/packages/dol-edge/candidate-v1/{name}"
    row = fetch(f"contents/{path}?ref={private}")
    if (
        row.get("type") != "file"
        or row.get("path") != path
        or row.get("encoding") != "base64"
        or type(row.get("size")) is not int
        or not 0 < row["size"] <= 128 * 1024
        or not isinstance(row.get("content"), str)
        or len(row["content"]) > 256 * 1024
    ):
        raise ValueError("Invalid DOL Edge artifact")
    raw = base64.b64decode("".join(row["content"].split()), validate=True)
    if len(raw) != row["size"]:
        raise ValueError("DOL Edge artifact size mismatch")
    return raw


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != "DOL_EDGE_TRANSPORT_PRODUCTION_RELEASE_V1"
        or evidence["commit"] != commit
        or candidate != CANDIDATE_SHA256
        or evidence["candidate_sha256"] != candidate
        or not SHA.fullmatch(commit)
        or not SHA.fullmatch(evidence["private_commit"])
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["activation_allowed"] is not False
    ):
        raise ValueError("DOL Edge evidence identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("DOL Edge evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(v, str) and v.strip() for v in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("DOL Edge review missing")
    if evidence["management_api_test_status"] != "PASS":
        raise ValueError("DOL Edge deployment method not qualified")


def prepare(private, project, read=read_file):
    if not re.fullmatch(r"[a-z0-9]{20}", project):
        raise ValueError("Invalid target project")
    raw = read(private, "manifest.json")
    if digest(raw) != CANDIDATE_SHA256:
        raise ValueError("Unpinned DOL Edge manifest")
    manifest = json.loads(raw)
    if (
        set(manifest) != {"schema_version", "package", "scope", "files"}
        or type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
        or manifest["package"] != PACKAGE
        or manifest["scope"] != "SIGNED_HOSTED_TEST_SOURCE_BUNDLE"
        or set(manifest["files"]) != set(FILES)
    ):
        raise ValueError("DOL Edge manifest shape")
    files = {name: read(private, name) for name in FILES}
    if any(digest(raw) != manifest["files"][name] for name, raw in files.items()):
        raise ValueError("DOL Edge source drift")
    url = f"https://{project}.supabase.co"
    config = {"enabled": True, "projectUrl": url, "audience": f"{url}/functions/v1/{SLUG}"}
    sources = {name: files[name] for name in SOURCE}
    sources["worker_config.ts"] = (
        "export const config = " + json.dumps(config, separators=(",", ":")) + ";\n"
    ).encode()
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, content in sorted(sources.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            archive.writestr(info, content)
    return stream.getvalue()
