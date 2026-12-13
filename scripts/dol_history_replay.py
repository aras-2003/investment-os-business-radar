"""Offline DOL historical replay input: immutable private originals, no DB/network I/O."""

import base64
import hashlib
from pathlib import Path

from scripts.dol_history_candidate import REPORTS, SCOPE, coverage, parse_history
from scripts.dol_release_capture import extract_text, numbered_url, validate_pdf

PROFILE = "DOL_CLAIMS_HISTORY_PDF_V1"
CAPTURES = (
    (
        REPORTS[0],
        "https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20251562.pdf",
        472088,
        "9519c724f07799e457a496a85d187d99d124a85426a58e1f8162781e584bc0b3",
        "74eb392a62ef55a00563c62327c929a9d11acdef7296f1bc13be30e1385993f4",
    ),
    (
        REPORTS[1],
        "https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261749.pdf",
        538195,
        "53b00b0e889c7db8c832ac4fb0455567d97e142abada1cf2064ce9e7f4e92a3a",
        "6f31a8218826a60aaba09c68ec02c75861bac10d5d4e327e36965ce86fd09f17",
    ),
)


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def row_digest(rows):
    return sha256("\n".join(f"{r['date']}|{r['value']}" for r in rows).encode("ascii"))


def decode_original(encoded, expected):
    report, url, size, digest, rows_digest = expected
    if type(encoded) is not bytes or len(encoded) != 4 * ((size + 2) // 3) + 1:
        raise ValueError("DOL_HISTORY_ARCHIVE_SIZE")
    if not encoded.endswith(b"\n"):
        raise ValueError("DOL_HISTORY_ARCHIVE_ENCODING")
    raw = base64.b64decode(encoded[:-1], validate=True)
    validate_pdf(raw)
    if len(raw) != size or sha256(raw) != digest:
        raise ValueError("DOL_HISTORY_ARCHIVE_DIGEST")
    release, first, last = report
    text = extract_text(raw, pages=12)
    if numbered_url(text, release) != url:
        raise ValueError("DOL_HISTORY_ARCHIVE_IDENTITY")
    rows = parse_history(text, release, first, last)
    if len(rows) != 54 or row_digest(rows) != rows_digest:
        raise ValueError("DOL_HISTORY_ARCHIVE_ROWS_DIGEST")
    return raw, {
        "scope": SCOPE,
        "source_profile": PROFILE,
        "source_url": url,
        "sha256": digest,
        "bytes": size,
        "rows_sha256": rows_digest,
        "release_date": release.isoformat(),
        "published_at": release.isoformat() + "T13:30:00+00:00",
        "rows": rows,
        "canonical_ingest_authorized": False,
        "point_in_time_certified": False,
    }


def load_originals(directory):
    captures = [
        decode_original(
            (directory / (expected[0][0].isoformat() + ".pdf.b64")).read_bytes(), expected
        )
        for expected in CAPTURES
    ]
    summary = coverage([item[1] for item in captures])
    if summary["distinct_weeks"] != 103 or summary["retained_source_vintages"] != 108:
        raise ValueError("DOL_HISTORY_ARCHIVE_COVERAGE")
    return captures, summary


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-directory", type=Path, required=True)
    args = parser.parse_args()
    try:
        captures, summary = load_originals(args.private_directory)
    except (ValueError, OSError, TypeError):
        print("BLOCKED: immutable DOL original validation")
        return 1
    print(
        f"PASS: {len(captures)} immutable PDFs, "
        f"{summary['distinct_weeks']} weeks, {summary['retained_source_vintages']} vintage rows"
    )
    print("Research only: no DB writes, no provider calls, no PIT or canonical admission")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
