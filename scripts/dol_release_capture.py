"""Capture the dated DOL official release, without DB writes or scheduler changes."""

import argparse
import hashlib
import json
import re
import subprocess
from datetime import date, timedelta
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener

ARCHIVE = re.compile(
    r"https://www\.dol\.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/[0-9]{8}\.pdf"
)
MAX_PDF_BYTES = 4 * 1024 * 1024
MAX_TEXT_CHARS = 100_000
MONTHS = (
    "January February March April May June July August September October November December"
).split()
NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
ROW = re.compile(
    rf"^\s*4-Wk Moving Average \(SA\)\s+({NUMBER})\s+({NUMBER})"
    rf"\s+([+-]?{NUMBER})\s+({NUMBER})\s+({NUMBER})\s*$",
    re.MULTILINE,
)
TABLE_TITLE = "UNEMPLOYMENT INSURANCE DATA FOR REGULAR STATE PROGRAMS"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("DOL_REDIRECT_REJECTED")


def validate_url(url):
    if not isinstance(url, str) or not ARCHIVE.fullmatch(url):
        raise ValueError("DOL_DATED_ARCHIVE_URL_REQUIRED")


def fetch_pdf(url):
    validate_url(url)
    return fetch_bounded_pdf(url)


def fetch_bounded_pdf(url):
    """Bounded GET to one of the two official archive address formats."""
    dated = re.fullmatch(r"https://oui\.doleta\.gov/press/(\d{4})/(\d{6})\.pdf", url)
    if not ARCHIVE.fullmatch(url):
        if not dated:
            raise ValueError("DOL_UNAPPROVED_ARCHIVE")
        year, stamp = dated.groups()
        day = date(int(year), int(stamp[:2]), int(stamp[2:4]))
        if stamp[4:] != year[-2:] or dated_archive_url(day) != url:
            raise ValueError("DOL_UNAPPROVED_ARCHIVE")
    opener = build_opener(NoRedirect())
    request = Request(url, headers={"Accept": "application/pdf", "User-Agent": "BusinessRadar/1.0"})
    with opener.open(request, timeout=20) as response:
        if response.status != 200 or response.headers.get_content_type() != "application/pdf":
            raise ValueError("DOL_HTTP_OR_CONTENT_TYPE")
        pdf = response.read(MAX_PDF_BYTES + 1)
    validate_pdf(pdf)
    return pdf


def validate_pdf(pdf):
    if not 0 < len(pdf) <= MAX_PDF_BYTES or not pdf.startswith(b"%PDF-"):
        raise ValueError("DOL_PDF_SIZE_OR_SIGNATURE")


def extract_text(pdf, *, pages=4):
    validate_pdf(pdf)
    if pages not in (4, 12):
        raise ValueError("DOL_PAGE_BOUND")
    result = subprocess.run(
        ["pdftotext", "-layout", "-f", "1", "-l", str(pages), "-", "-"],
        input=pdf,
        capture_output=True,
        check=True,
        timeout=15,
    )
    text = result.stdout.decode("utf-8", errors="strict")
    if len(text) > MAX_TEXT_CHARS:
        raise ValueError("DOL_TEXT_TOO_LARGE")
    return text


def month_day(value):
    return f"{MONTHS[value.month - 1]} {value.day}"


def integer(value):
    return int(value.replace(",", ""))


def one(pattern, text, error):
    matches = list(re.finditer(pattern, text, flags=re.MULTILINE))
    if len(matches) != 1:
        raise ValueError(error)
    return matches[0]


def parse_release(text, release_date, expected_dates):
    """Select the initial-claims table, never the insured-unemployment average."""
    if not 0 < len(text) <= MAX_TEXT_CHARS:
        raise ValueError("DOL_TEXT_SIZE")
    if (
        len(expected_dates) != 2
        or expected_dates[1] - expected_dates[0] != timedelta(days=7)
        or any(day.weekday() != 5 for day in expected_dates)
        or not 1 <= (release_date - expected_dates[1]).days <= 10
    ):
        raise ValueError("DOL_EXPECTED_PAIR_SCOPE")
    first = text.split("\f", 1)[0]
    flat = " ".join(first.split())
    date_label = re.escape(f"{month_day(release_date)}, {release_date.year}")
    one(
        rf"8:30\s*A\.M\.\s*\(Eastern\)\s+\w+,\s+{date_label}\b",
        flat,
        "DOL_RELEASE_DATE_MISMATCH",
    )
    if flat.count("UNEMPLOYMENT INSURANCE WEEKLY CLAIMS") != 1:
        raise ValueError("DOL_RELEASE_IDENTITY")
    newest, prior = expected_dates[1], expected_dates[0]
    initial = flat.split("The advance seasonally adjusted insured unemployment rate", 1)
    if len(initial) != 2:
        raise ValueError("DOL_INITIAL_CLAIMS_SECTION_BOUNDARY")
    narrative = one(
        rf"In the week ending {re.escape(month_day(newest))},\s+"
        rf"the advance figure for seasonally adjusted initial claims was {NUMBER},"
        rf".*?The 4-week moving average was ({NUMBER}),",
        initial[0],
        "DOL_INITIAL_CLAIMS_NARRATIVE",
    )
    # Restrict to the first regular-program table, before the insured-unemployment table.
    if text.count(TABLE_TITLE) != 1:
        raise ValueError("DOL_TABLE_IDENTITY")
    table = text.split(TABLE_TITLE, 1)[1]
    headers = list(re.finditer(r"^\s*WEEK ENDING\b[^\n]*", table, re.MULTILINE))
    if len(headers) < 2:
        raise ValueError("DOL_TABLE_HEADERS")
    header = " ".join(headers[0].group().split())
    expected_header = (
        f"WEEK ENDING {month_day(newest)} {month_day(prior)} Change "
        f"{month_day(prior - timedelta(days=7))} Prior Year"
    )
    if not re.fullmatch(re.escape(expected_header) + r"(?:\s*1)?", header):
        raise ValueError("DOL_TABLE_DATE_MISMATCH")
    block = table[headers[0].end() : headers[1].start()]
    if not re.search(r"^\s*Initial Claims \(SA\)\s+", block, re.MULTILINE):
        raise ValueError("DOL_INITIAL_CLAIMS_TABLE")
    if not re.search(r"^\s*Initial Claims \(NSA\)\s+", block, re.MULTILINE):
        raise ValueError("DOL_INITIAL_CLAIMS_TABLE")
    rows = list(ROW.finditer(block))
    if len(rows) != 1:
        raise ValueError("DOL_MOVING_AVERAGE_ROW")
    current, previous, change, older, year_ago = map(integer, rows[0].groups())
    if not all(0 < n <= 20_000_000 for n in (current, previous, older, year_ago)):
        raise ValueError("DOL_VALUE_RANGE")
    if current - previous != change or current != integer(narrative[1]):
        raise ValueError("DOL_TABLE_NARRATIVE_OR_DELTA_MISMATCH")
    return [
        {"date": prior.isoformat(), "value": previous},
        {"date": newest.isoformat(), "value": current},
    ]


def capture(url, release_date, expected_dates, *, pdf=None):
    """Return bounded dated evidence; this is not canonical ingestion authorization."""
    validate_url(url)
    local_fixture = pdf is not None
    if pdf is None:
        pdf = fetch_pdf(url)
    validate_pdf(pdf)
    rows = parse_release(extract_text(pdf), release_date, expected_dates)
    return {
        "contract": "dol_official_release_capture_v1",
        "source_url": url,
        "release_date": release_date.isoformat(),
        "capture_method": "official_release_table",
        "source_field": "4-Wk Moving Average (SA)",
        "unit": "PERSONS",
        "sha256": hashlib.sha256(pdf).hexdigest(),
        "bytes": len(pdf),
        "rows": rows,
        "status": "LOCAL_FIXTURE_NOT_LIVE_EVIDENCE" if local_fixture else "CAPTURED_NOT_INGESTED",
    }


def dated_archive_url(release_date):
    if type(release_date) is not date:
        raise ValueError("DOL_TYPED_RELEASE_DATE")
    return f"https://oui.doleta.gov/press/{release_date.year}/{release_date:%m%d%y}.pdf"


def numbered_url(text, release_date):
    match = one(
        r"Release Number:\s*USDL\s+(\d{2})-(\d{4})-NAT\b",
        text,
        "DOL_RELEASE_NUMBER_MISSING_OR_AMBIGUOUS",
    )
    if match[1] != f"{release_date.year % 100:02d}":
        raise ValueError("DOL_RELEASE_NUMBER_YEAR")
    return (
        "https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/"
        f"{release_date.year}{match[2]}.pdf"
    )


def capture_dated(release_date, expected_dates):
    """Resolve the actual edition with two bounded GETs, no latest-PDF fallback."""
    discovery_url = dated_archive_url(release_date)
    archive_pdf = fetch_bounded_pdf(discovery_url)
    archive_text = extract_text(archive_pdf, pages=12)
    archive_rows = parse_release(
        "\f".join(archive_text.split("\f")[:4]), release_date, expected_dates
    )
    url = numbered_url(archive_text, release_date)
    result = capture(url, release_date, expected_dates)
    if result["rows"] != archive_rows:
        raise ValueError("DOL_ARCHIVE_MIRROR_PAIR_MISMATCH")
    result["archive_discovery"] = {
        "source_url": discovery_url,
        "sha256": hashlib.sha256(archive_pdf).hexdigest(),
        "bytes": len(archive_pdf),
        "pair_parity": True,
    }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Exact numbered PDF; omit for dated archive discovery.")
    parser.add_argument("--release-date", type=date.fromisoformat, required=True)
    parser.add_argument("--expected-dates", nargs=2, type=date.fromisoformat, required=True)
    parser.add_argument("--pdf", type=Path, help="Local TEST fixture; never proof of live capture.")
    args = parser.parse_args()
    if args.pdf and not args.url:
        parser.error("--pdf requires --url for local fixture identification")
    if args.url:
        pdf = args.pdf.read_bytes() if args.pdf else None
        result = capture(args.url, args.release_date, args.expected_dates, pdf=pdf)
    else:
        result = capture_dated(args.release_date, args.expected_dates)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
