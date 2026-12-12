"""Deterministic BLS-only edit of a privately reconciled shared macro worker.

This tool does not connect to a database or authorize deployment.
"""

import argparse
import hashlib
import re
import sys
from pathlib import Path

IDENTITY = "CREATE OR REPLACE FUNCTION radar_runtime.macro_html_tick_v1()"
LEGACY = (
    "body:=jsonb_build_object('seriesid',jsonb_build_array('LNS14000000','CES0000000001'),"
    "'startyear',extract(year from (pd-interval '3 months'))::int::text,"
    "'endyear',extract(year from pd)::int::text)"
)
REPLACEMENT = "body:=investment_os_internal.br_bronze_bls_request_body_v1(pd)"
CONTEXT = """if grp='BLS_EMP' then
  r_id:=net.http_post(url:=uri,headers:='{"Content-Type":"application/json"}'::jsonb,"""
SUFFIX = ",timeout_milliseconds:=15000);"


def patch_worker(baseline, expected_sha256):
    if not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise ValueError("Invalid reviewed baseline digest")
    if hashlib.sha256(baseline).hexdigest() != expected_sha256:
        raise ValueError("Worker baseline drift")
    source = baseline.decode("utf-8")
    if (
        not source.startswith(IDENTITY + "\n")
        or source.count(IDENTITY) != 1
        or source.count(LEGACY) != 1
        or source.count(CONTEXT + LEGACY + SUFFIX) != 1
        or REPLACEMENT in source
    ):
        raise ValueError("Unexpected BLS dispatch contract")
    return source.replace(LEGACY, REPLACEMENT, 1).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        candidate = patch_worker(args.baseline.read_bytes(), args.expected_sha256)
        # Exclusive create, private mode, never overwrite a reviewed artifact.
        import os

        with os.fdopen(
            os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
        ) as stream:
            stream.write(candidate)
    except (OSError, ValueError):
        print("BLOCKED: BLS patch precondition or private artifact write failed", file=sys.stderr)
        return 1
    print("PASS: BLS-only candidate generated; TEST/release authorization still required")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
