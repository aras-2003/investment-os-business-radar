"""Offline BLS latest-vintage research candidate. No DB, network or live writes."""

import argparse
import hashlib
import json
import re
from calendar import monthrange
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
PAYROLL = "CES0000000001"
UNEMP = "LNS14000000"
SERIES = (PAYROLL, UNEMP)
WINDOWS = ((1999, 2008), (2008, 2017), (2017, 2026))
MAX_BYTES = 262144
START = date(2000, 1, 31)
END = date(2026, 11, 30)
SCOPE = "BLS_LATEST_VINTAGE_RESEARCH_ONLY"
KNOWN_GAP = (UNEMP, date(2025, 10, 31))
GAP_SOURCE = "https://www.bls.gov/cps/methods/2025-federal-government-shutdown-impact-cps.htm"


def request_plan():
    return [{"seriesid": list(SERIES), "startyear": str(a), "endyear": str(b)} for a, b in WINDOWS]


def month_end(year, month):
    return date(year, month, monthrange(year, month)[1])


def months(start, end):
    return [
        month_end(y, m)
        for y in range(start.year, end.year + 1)
        for m in range(1, 13)
        if start <= month_end(y, m) <= end
    ]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def decode_window(raw, start, end):
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Invalid response size")
    response = json.loads(raw)
    if response["status"] != "REQUEST_SUCCEEDED" or response.get("message"):
        raise ValueError("BLS response not clean success")
    rows = response["Results"]["series"]
    if len(rows) != len(SERIES) or {row["seriesID"] for row in rows} != set(SERIES):
        raise ValueError("Unexpected BLS series")
    points, seen = {}, set()
    for series in rows:
        code = series["seriesID"]
        for row in series["data"]:
            year, period, value = row["year"], row["period"], row["value"]
            if not isinstance(year, str) or not re.fullmatch(r"[0-9]{4}", year):
                raise ValueError("Invalid year")
            if not start <= int(year) <= end:
                raise ValueError("Out-of-window year")
            if period == "M13":
                continue
            if not isinstance(period, str) or not re.fullmatch(r"M(0[1-9]|1[0-2])", period):
                raise ValueError("Invalid period")
            key = (code, month_end(int(year), int(period[1:])))
            if key in seen:
                raise ValueError("Duplicate observation")
            seen.add(key)
            if key == KNOWN_GAP and value in {"-", "—", ""}:
                continue
            if not isinstance(value, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
                raise ValueError("Invalid value")
            number = Decimal(value)
            if code == PAYROLL and not 0 < number == number.to_integral_value():
                raise ValueError("Invalid payroll level")
            if code == UNEMP and not 0 <= number <= 100:
                raise ValueError("Invalid unemployment rate")
            points[key] = number
    return points


def make_candidate(captures):
    """Three (raw bytes, actual captured_at ISO) tuples in request-plan order."""
    if len(captures) != len(WINDOWS):
        raise ValueError("Expected three captured windows")
    points, lineage, metadata = {}, {}, []
    for (start, end), (raw, captured_at) in zip(WINDOWS, captures, strict=True):
        stamp = datetime.fromisoformat(captured_at)
        if stamp.tzinfo is None or stamp.date() <= END:
            raise ValueError("Invalid actual capture timestamp")
        expected = set(months(month_end(start, 1), min(month_end(end, 12), END)))
        result = decode_window(raw, start, end)
        expected_keys = {(series, day) for series in SERIES for day in expected} - {KNOWN_GAP}
        if set(result) != expected_keys:
            raise ValueError("Incomplete or unexpected window coverage")
        fingerprint = sha(raw)
        metadata.append(
            {"startyear": start, "endyear": end, "captured_at": captured_at, "sha256": fingerprint}
        )
        for key, value in result.items():
            if key in points and points[key] != value:
                raise ValueError("Overlapping window conflict")
            points[key] = value
            lineage.setdefault(key, []).append(fingerprint)
    output = []
    previous = month_end(1999, 12)
    for day in months(START, END):
        level = points[PAYROLL, day]
        old = points[PAYROLL, previous]
        for code, unit, value, keys in (
            ("DR_RAW_PAYROLL_LEVEL", "THOUSAND_PERSONS", level, [(PAYROLL, day)]),
            (
                "DR_RAW_PAYROLL_CHANGE",
                "THOUSAND_PERSONS",
                level - old,
                [(PAYROLL, day), (PAYROLL, previous)],
            ),
            ("DR_RAW_UNEMP_RATE", "PERCENT", points.get((UNEMP, day)), [(UNEMP, day)]),
        ):
            if value is None:
                continue
            output.append(
                {
                    "indicator_code": code,
                    "observation_date": day.isoformat(),
                    "value": format(value, "f"),
                    "unit": unit,
                    "capture_sha256": sorted({h for key in keys for h in lineage[key]}),
                }
            )
        previous = day
    return {
        "scope": SCOPE,
        "point_in_time": False,
        "canonical_ingest_authorized": False,
        "source_url": URL,
        "captures": metadata,
        "documented_gaps": [
            {
                "indicator_code": "DR_RAW_UNEMP_RATE",
                "observation_date": KNOWN_GAP[1].isoformat(),
                "reason": "NOT_COLLECTED",
                "evidence_url": GAP_SOURCE,
            }
        ],
        "observations": output,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", nargs=2, action="append", metavar=("FILE", "CAPTURED_AT"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.capture and not args.output:
        print(json.dumps(request_plan(), indent=2))
        return 0
    if not args.capture or not args.output:
        parser.error("Provide three captures and an output path")
    candidate = make_candidate([(Path(p).read_bytes(), stamp) for p, stamp in args.capture])
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(candidate, output, sort_keys=True, indent=2)
        output.write("\n")
    print(f"RESEARCH ONLY: {len(candidate['observations'])} observations; no canonical writes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
