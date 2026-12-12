"""Read-only live DOL transport check. Never print captured data or hashes."""

import argparse
from datetime import date

from scripts.dol_release_capture import capture_dated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-date", type=date.fromisoformat, required=True)
    parser.add_argument("--expected-dates", nargs=2, type=date.fromisoformat, required=True)
    args = parser.parse_args()
    try:
        evidence = capture_dated(args.release_date, args.expected_dates)
        if (
            evidence["status"] != "CAPTURED_NOT_INGESTED"
            or len(evidence["rows"]) != 2
            or evidence["archive_discovery"]["pair_parity"] is not True
        ):
            raise ValueError("DOL_LIVE_EVIDENCE_INCOMPLETE")
    except Exception as exc:
        # Avoid dumping provider response, URL, source values or local paths.
        reason = str(exc)
        safe = reason if isinstance(exc, ValueError) and reason.startswith("DOL_") else ""
        print(f"FAIL: DOL read-only live probe: {type(exc).__name__} {safe}".rstrip())
        return 1
    print("PASS: dated and numbered official PDFs, exact date/pair and mirror parity")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
