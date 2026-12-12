"""Compare Deno and Poppler on identical public PDF bytes; no DB or retained data."""

import argparse
import json
import re
import subprocess
import tempfile
from datetime import date
from pathlib import Path

from scripts.dol_release_capture import (
    dated_archive_url,
    extract_text,
    fetch_bounded_pdf,
    parse_release,
)

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / "tests/fixtures/dol_edge_pdf_candidate.ts"
LOCK = ROOT / "tests/fixtures/dol_edge_pdf_candidate.lock"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-date", type=date.fromisoformat, required=True)
    parser.add_argument("--expected-dates", nargs=2, type=date.fromisoformat, required=True)
    args = parser.parse_args()
    try:
        pdf = fetch_bounded_pdf(dated_archive_url(args.release_date))
        reference = parse_release(extract_text(pdf), args.release_date, args.expected_dates)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "release.pdf"
            path.write_bytes(pdf)
            lock_args = (
                ["--frozen", f"--lock={LOCK}"]
                if LOCK.exists()
                else [f"--lock={Path(directory) / 'candidate.lock'}"]
            )
            result = subprocess.run(
                [
                    "deno",
                    "run",
                    "--no-config",
                    *lock_args,
                    f"--allow-read={path}",
                    str(CANDIDATE),
                    str(path),
                    args.release_date.isoformat(),
                    *(day.isoformat() for day in args.expected_dates),
                ],
                capture_output=True,
                check=True,
                text=True,
                timeout=30,
            )
            evidence = json.loads(result.stdout)
            if not LOCK.exists():
                # Public dependency metadata only; never output captured observations.
                print("LOCK_CANDIDATE:", (Path(directory) / "candidate.lock").read_text())
        if evidence["rows"] != reference:
            raise ValueError("DOL_EDGE_REFERENCE_MISMATCH")
        print(f"PASS: Deno / Poppler exact pair parity; elapsed_ms={evidence['elapsed_ms']}")
        return 0
    except subprocess.CalledProcessError as exc:
        # Emit only allowlisted diagnostic codes, never provider body or values.
        codes = sorted(set(re.findall(r"\bDOL_[A-Z_]+\b", exc.stderr or "")))
        print("FAIL: Deno subprocess", exc.returncode, ",".join(codes))
        return 1
    except Exception as exc:
        reason = str(exc)
        safe = reason if isinstance(exc, ValueError) and reason.startswith("DOL_") else ""
        print(f"FAIL: Deno parity: {type(exc).__name__} {safe}".rstrip())
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
