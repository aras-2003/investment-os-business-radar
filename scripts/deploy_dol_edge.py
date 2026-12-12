"""Protected first deployment of DOL Edge, without SQL or secret provisioning."""

import io
import json
import os
import re
import secrets
import subprocess
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from scripts.check_package_cd_protection import exact_main
from scripts.check_package_cd_protection import main as protection_main
from scripts.deploy_bls_cutover import exact_private_main
from scripts.deploy_nbp_cutover import database_env, psql
from scripts.dol_edge_release import PACKAGE, SLUG, SOURCE, TEST_SLUG, prepare, validate_evidence
from scripts.release_packages import unwrap_evidence
from scripts.treasury_edge_release import ENTRYPOINT as TREASURY_ENTRYPOINT
from scripts.treasury_edge_release import SLUG as TREASURY_SLUG
from scripts.treasury_edge_release import SOURCE as TREASURY_SOURCE
from scripts.treasury_edge_release import TEST_SLUG as TREASURY_TEST_SLUG

API = "https://api.supabase.com/v1/projects/"
MAX_RESPONSE = 128 * 1024
WORKER_SLUGS = {SLUG, TEST_SLUG, TREASURY_SLUG, TREASURY_TEST_SLUG}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url, method="GET", token=None, data=None, content_type=None):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if content_type:
        headers["Content-Type"] = content_type
    req = Request(url, method=method, headers=headers, data=data)
    with build_opener(NoRedirect()).open(req, timeout=90) as response:
        raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError("Oversized Edge API response")
        return response.status, json.loads(raw) if raw else None


def multipart(bundle, slug=SLUG):
    """Expand only the fixed verified sources into separate multipart file parts."""
    if slug not in WORKER_SLUGS:
        raise ValueError("Unknown worker slug")
    treasury = slug in {TREASURY_SLUG, TREASURY_TEST_SLUG}
    names = TREASURY_SOURCE if treasury else (*SOURCE, "worker_config.ts")
    if len(bundle) > 1024 * 1024:
        raise ValueError("Oversized Edge source bundle")
    try:
        with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
            members = archive.infolist()
            if (
                len(members) != len(names)
                or {member.filename for member in members} != set(names)
                or any(not 0 < member.file_size <= 128 * 1024 for member in members)
            ):
                raise ValueError("Unexpected Edge source members")
            files = {name: archive.read(name) for name in names}
    except zipfile.BadZipFile as error:
        raise ValueError("Invalid Edge source bundle") from error
    boundary = "br-" + secrets.token_hex(24)
    if any(boundary.encode() in raw for raw in files.values()):
        raise ValueError("Multipart boundary collision")
    fields = {
        "entrypoint_path": TREASURY_ENTRYPOINT if treasury else "index.ts",
        "name": slug,
        "verify_jwt": True,
        "static_patterns": [],
    }
    if not treasury:
        fields["import_map_path"] = "deno.json"
    metadata = json.dumps(fields)
    parts = [
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="metadata"\r\n\r\n{metadata}\r\n'
        ).encode()
    ]
    for name in names:
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n"
            ).encode()
        )
        parts.extend((files[name], b"\r\n"))
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def validate_metadata(row, slug=SLUG):
    if (
        row.get("slug") != slug
        or row.get("status") != "ACTIVE"
        or row.get("verify_jwt") is not True
        or type(row.get("version")) is not int
        or row["version"] != 1
        or not re.fullmatch(r"[a-f0-9]{64}", row.get("ezbr_sha256", ""))
    ):
        raise ValueError("Unexpected Edge release metadata")
    return row["ezbr_sha256"]


def deploy(project, bundle, token, call=request, before_write=lambda: None, *, slug=SLUG):
    if (
        slug not in WORKER_SLUGS
        or not re.fullmatch(r"[a-z0-9]{20}", project)
        or not token.strip()
    ):
        raise ValueError("Missing or invalid Edge target/credential")
    endpoint = API + project + "/functions/"
    try:
        call(endpoint + slug, token=token)
    except HTTPError as error:
        if error.code != 404:
            raise
    else:
        raise ValueError("Existing Edge worker: manual reconciliation required")
    data, content_type = multipart(bundle, slug)
    before_write()
    status, row = call(
        endpoint + "deploy?slug=" + slug,
        method="POST",
        token=token,
        data=data,
        content_type=content_type,
    )
    if status != 201:
        raise ValueError("Unexpected Edge deploy status")
    digest = validate_metadata(row, slug)
    status, actual = call(endpoint + slug, token=token)
    if status != 200 or validate_metadata(actual, slug) != digest:
        raise ValueError("Edge readback drift")
    # An unauthenticated request must not reach the worker transport.
    try:
        call(
            f"https://{project}.supabase.co/functions/v1/{slug}",
            method="POST",
            data=b"{}",
            content_type="application/json",
        )
    except HTTPError as error:
        if error.code != 401:
            raise
    else:
        raise ValueError("Unsigned request not rejected")
    return digest


def main():
    write_started = False

    def before_write():
        nonlocal write_started
        exact_main(commit)
        exact_private_main(private)
        write_started = True

    try:
        if os.environ.get("BR_RELEASE_PACKAGE") != PACKAGE or protection_main(["--approved"]):
            return 1
        commit = os.environ["GITHUB_SHA"]
        candidate = os.environ["CANDIDATE_SHA256"]
        evidence = unwrap_evidence(os.environ["BR_RELEASE_EVIDENCE"], PACKAGE, commit, candidate)
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
        private = evidence["private_commit"]
        project = evidence["project_ref"]
        token = os.environ["BR_PROD_EDGE_ACCESS_TOKEN"]
        exact_private_main(private)
        bundle = prepare(private, project)
        # Reuse the established TLS database identity check, read-only.
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "supabase-ca.pem"
            cert.write_text(os.environ["BR_PROD_DB_CA"], encoding="utf-8")
            cert.chmod(0o600)
            env = database_env(evidence, cert)
            if (
                psql(
                    env,
                    "BEGIN READ ONLY; SELECT current_user='postgres' "
                    "AND current_database()='postgres' "
                    "AND to_regprocedure('radar_runtime.finalize_bound_source_run_v1(text)') "
                    "IS NOT NULL AND to_regprocedure('radar_runtime.dol_tick_v1()') IS NULL; ROLLBACK;",
                )
                != "t"
            ):
                raise ValueError("DOL transport-only baseline not confirmed")
        digest = deploy(project, bundle, token, before_write=before_write)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        if write_started:
            print("BLOCKED: Edge deployment outcome requires reconciliation; no automatic retry")
        else:
            print("BLOCKED: Edge protected preflight failed (details redacted)")
        return 1
    print(f"EDGE VERIFIED: {SLUG}, version 1, JWT enabled, bundle {digest}")
    print("No SQL activation, secrets, or scheduler changed")
    return 0
