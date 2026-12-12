"""One real-source Bronze integration test: disposable PostgreSQL only."""

import base64
import hashlib
import http.client
import json
import re
import ssl
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = "home.treasury.gov"
PATH = "/sites/default/files/interest-rates/yield.xml"
URL = "https://" + HOST + PATH
MAX_BYTES = 65536
CONTAINER = "treasury-live-isolated"
PARSER = "business-radar/bronze/treasury/parse_snapshot_v1.sql"
TABLE = "business-radar/bronze/shared/capture_schema_v1.sql"


def fetch_snapshot():
    """Fetch once; never forward credentials, follow redirects, or persist the body."""
    conn = http.client.HTTPSConnection(HOST, timeout=15, context=ssl.create_default_context())
    try:
        conn.request(
            "GET",
            PATH,
            headers={"Accept": "application/xml, text/xml", "Accept-Encoding": "identity"},
        )
        response = conn.getresponse()
        media = (response.getheader("Content-Type") or "").split(";", 1)[0].strip().lower()
        if response.status != 200 or response.getheader("Location") is not None:
            raise ValueError("SOURCE_STATUS_OR_REDIRECT")
        if media not in {"application/xml", "text/xml"}:
            raise ValueError("SOURCE_MEDIA")
        if (response.getheader("Content-Encoding") or "identity").lower() != "identity":
            raise ValueError("SOURCE_ENCODING")
        length = response.getheader("Content-Length")
        if length is not None and (not re.fullmatch(r"[0-9]+", length) or int(length) > MAX_BYTES):
            raise ValueError("SOURCE_LENGTH")
        body = response.read(MAX_BYTES + 1)
        if not body or len(body) > MAX_BYTES or (length is not None and int(length) != len(body)):
            raise ValueError("SOURCE_BODY_SIZE")
        body.decode("utf-8", errors="strict")
        return body, media, datetime.now(timezone.utc)
    finally:
        conn.close()


def capture_sql(body, media, retrieved):
    """Fixed SQL with validated base64 and UTC timestamp literals, no caller-selected SQL."""
    if (
        not isinstance(body, bytes)
        or not 1 <= len(body) <= MAX_BYTES
        or media not in {"application/xml", "text/xml"}
        or retrieved.tzinfo is None
        or retrieved.utcoffset() is None
    ):
        raise ValueError("INVALID_CAPTURE")
    body.decode("utf-8", errors="strict")
    encoded = base64.b64encode(body).decode("ascii")
    stamp = retrieved.astimezone(timezone.utc).isoformat()
    digest = hashlib.sha256(body).hexdigest()
    return f"""
BEGIN;
DO $capture$
DECLARE
    body_bytes bytea := decode('{encoded}', 'base64');
    acquired timestamptz := TIMESTAMPTZ '{stamp}';
    parsed jsonb;
    first_id uuid;
    repeated_id uuid;
    stored_digest text;
    stored_retrieved timestamptz;
BEGIN
    parsed := investment_os_internal.br_bronze_treasury_parse_snapshot_v1(
        convert_from(body_bytes, 'UTF8'), (acquired AT TIME ZONE 'UTC')::date);
    IF (parsed->>'row_count')::int NOT BETWEEN 1 AND 63
       OR parsed->>'timestamp_basis' <> 'CURRENT_SNAPSHOT_PUBLICATION_UNKNOWN'
    THEN RAISE EXCEPTION 'CAPTURE_PARSER_CONTRACT'; END IF;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile,source_url,retrieved_at,media_type,parser_version,body)
    VALUES ('US_TREASURY_STATIC','{URL}',acquired,'{media}','1.0.0',body_bytes)
    RETURNING capture_id,body_sha256 INTO first_id,stored_digest;
    IF stored_digest IS DISTINCT FROM '{digest}' THEN RAISE EXCEPTION 'CAPTURE_HASH'; END IF;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile,source_url,retrieved_at,media_type,parser_version,body)
    VALUES ('US_TREASURY_STATIC','{URL}',acquired,'{media}','1.0.0',body_bytes)
    ON CONFLICT (source_profile,body_sha256) DO NOTHING;
    SELECT c.capture_id,c.retrieved_at INTO repeated_id,stored_retrieved
    FROM investment_os_internal.br_bronze_capture_v1 c
    WHERE c.source_profile='US_TREASURY_STATIC' AND c.body_sha256=stored_digest;
    IF first_id IS DISTINCT FROM repeated_id OR stored_retrieved IS DISTINCT FROM acquired
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1) <> 1
    THEN RAISE EXCEPTION 'CAPTURE_REPLAY'; END IF;
END;
$capture$;
COMMIT;
"""


def verified_artifact(path, ledger):
    entries = [row for row in ledger["migrations"] if row["path"] == path]
    raw = (ROOT / path).read_bytes()
    if len(entries) != 1 or hashlib.sha256(raw).hexdigest() != entries[0]["sha256"]:
        raise ValueError("ARTIFACT_IDENTITY")
    return raw


def psql(sql, *, expected=None):
    """Never print SQL, payload, database errors, or arbitrary query output."""
    cmd = [
        "docker",
        "exec",
        "-i",
        CONTAINER,
        "psql",
        "-X",
        "-qAt",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "postgres",
        "-d",
        "postgres",
    ]
    result = subprocess.run(cmd, input=sql, capture_output=True, timeout=30, check=False)
    if result.returncode or (expected is not None and result.stdout.strip() != expected):
        raise ValueError("ISOLATED_DATABASE_ASSERTION")


def main():
    ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
    parser = verified_artifact(PARSER, ledger)
    schema = verified_artifact(TABLE, ledger)
    body, media, retrieved = fetch_snapshot()
    psql(
        b"CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN; "
        b"CREATE ROLE service_role NOLOGIN; CREATE SCHEMA investment_os_internal;"
    )
    psql(parser)
    psql(schema)
    psql(capture_sql(body, media, retrieved).encode())
    psql(
        b"SELECT count(*)=1 AND bool_and(body_sha256=encode(sha256(body),'hex')) "
        b"FROM investment_os_internal.br_bronze_capture_v1;",
        expected=b"t",
    )
    print("PASS: direct HTTPS, exact ledger parser, committed Bronze evidence, digest and replay")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("FAIL: Treasury live integration; no payload or diagnostics emitted")
