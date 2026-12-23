"""One isolated quota-only Edge diagnostic; never replace the runtime worker."""

import json
import re
import secrets
from contextlib import contextmanager
from urllib.error import HTTPError

from scripts.deploy_dol_edge import API, request

SLUG = "br-p01-cutover-quota-v1"


def multipart(source):
    raw = source.encode()
    if not 0 < len(raw) <= 8192:
        raise ValueError("Invalid quota diagnostic size")
    boundary = "br-" + secrets.token_hex(24)
    if boundary.encode() in raw:
        raise ValueError("Multipart boundary collision")
    metadata = json.dumps(
        {"entrypoint_path": "index.ts", "name": SLUG, "verify_jwt": True, "static_patterns": []}
    )
    header = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="metadata"\r\n\r\n'
        f'{metadata}\r\n--{boundary}\r\nContent-Disposition: form-data; name="file"; '
        'filename="index.ts"\r\nContent-Type: application/octet-stream\r\n\r\n'
    ).encode()
    return (
        header + raw + f"\r\n--{boundary}--\r\n".encode(),
        f"multipart/form-data; boundary={boundary}",
    )


def absent(endpoint, token, call):
    try:
        call(endpoint, token=token)
    except HTTPError as error:
        if error.code == 404:
            return
        raise
    raise ValueError("P01 quota diagnostic already exists; reconcile before retry")


def identity(row):
    if (
        not isinstance(row, dict)
        or row.get("slug") != SLUG
        or row.get("verify_jwt") is not True
        or row.get("version") != 1
        or row.get("status") != "ACTIVE"
        or not re.fullmatch(r"[a-f0-9-]{36}", row.get("id", ""))
        or not re.fullmatch(r"[a-f0-9]{64}", row.get("ezbr_sha256", ""))
    ):
        raise ValueError("Invalid quota diagnostic identity")
    return row["id"], row["ezbr_sha256"]


def cleanup(endpoint, token, expected, call):
    status, actual = call(endpoint, token=token)
    if status != 200 or identity(actual) != expected:
        raise ValueError("P01 quota diagnostic drift; manual reconciliation required")
    status, _ = call(endpoint, method="DELETE", token=token)
    if status != 200:
        raise ValueError("P01 quota diagnostic deletion unconfirmed")
    absent(endpoint, token, call)


@contextmanager
def temporary_probe(project, source, token, authorize, call=request):
    """Fail closed on existing/ambiguous state; deletion is limited to the exact created slug/id."""
    if not re.fullmatch(r"[a-z0-9]{20}", project) or not token.strip() or not authorize():
        raise ValueError("Invalid P01 diagnostic authorization")
    base = API + project + "/functions/"
    endpoint = base + SLUG
    absent(endpoint, token, call)
    data, content_type = multipart(source)
    if not authorize():
        raise ValueError("P01 diagnostic authorization changed")
    status, row = call(
        base + "deploy?slug=" + SLUG,
        method="POST",
        token=token,
        data=data,
        content_type=content_type,
    )
    if status != 201:
        raise ValueError("P01 diagnostic creation unconfirmed; reconcile before retry")
    expected = identity(row)
    try:
        status, actual = call(endpoint, token=token)
        if status != 200 or identity(actual) != expected:
            raise ValueError("P01 diagnostic readback drift")
        yield
    finally:
        cleanup(endpoint, token, expected, call)
