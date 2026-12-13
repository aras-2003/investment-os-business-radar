"""DOL two-year historical snapshot candidate; no DB writes or live scheduling."""

import hashlib
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from scripts.dol_release_capture import (
    dated_archive_url,
    extract_text,
    fetch_bounded_pdf,
    numbered_url,
    parse_release,
)

SCOPE = "DOL_DATED_HISTORY_RESEARCH_ONLY"
TITLE = "Seasonally Adjusted US Weekly UI Claims (in thousands)"
MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
DAY = rf"{MONTH} [0-9]{{1,2}}, [0-9]{{4}}"
INTEGER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
ROW = re.compile(
    rf"^({DAY})\s+({INTEGER})\s+([+-]?{INTEGER})\s+({INTEGER}\.[0-9]{{2}})"
    rf"(?:\s+{INTEGER}\s+[+-]?{INTEGER}\s+{INTEGER}\.[0-9]{{2}}\s+[0-9]+\.[0-9]+)?$"
)
START = date(2024, 12, 14)
END = date(2026, 11, 28)
# Exact dated candidates; the live 2026-12-10 receipt covers 2026-12-05.
REPORTS = (
    (date(2025, 12, 11), date(2024, 11, 30), date(2025, 12, 6)),
    (date(2026, 12, 3), date(2025, 11, 22), date(2026, 11, 28)),
)


def weeks(first, last):
    if first.weekday() != 5 or last.weekday() != 5 or last < first:
        raise ValueError("DOL_HISTORY_WINDOW")
    return [first + timedelta(weeks=i) for i in range((last - first).days // 7 + 1)]


def validate_history_header(header_lines):
    """Recognize the two column groups in both flat and Poppler layout headers."""
    header = " ".join(" ".join(line.split()) for line in header_lines)
    if header.count(TITLE) != 1 or "Week Ending" not in header:
        raise ValueError("DOL_HISTORY_HEADER")
    labels = [line for line in header_lines if TITLE not in " ".join(line.split())]
    flat = " ".join(" ".join(line.split()) for line in labels)
    if re.fullmatch(
        r"\s*Week Ending Initial Claims Change from Prior Week 4-Week Average "
        r"Insured Unemployment Change from Prior Week 4-Week Average IUR\s*",
        flat,
    ):
        return

    def positions(word):
        return sorted(
            match.start()
            for line in labels
            for match in re.finditer(r"\b" + re.escape(word) + r"\b", line)
        )

    initial, insured = positions("Initial"), positions("Insured")
    claims, unemployment = positions("Claims"), positions("Unemployment")
    moving, average = positions("4-Week"), positions("Average")
    if (
        len(initial) != 1
        or len(insured) != 1
        or len(claims) != 1
        or len(unemployment) != 1
        or len(moving) != 2
        or len(average) != 2
        or not initial[0] < moving[0] < insured[0] < moving[1]
        or not claims[0] < average[0] < unemployment[0] < average[1]
        or len(positions("IUR")) != 1
        or positions("IUR")[0] <= max(moving[1], average[1])
    ):
        raise ValueError("DOL_HISTORY_HEADER")


def parse_history(text, release, first, last):
    if not 0 < len(text) <= 100_000 or not 1 <= (release - last).days <= 10:
        raise ValueError("DOL_HISTORY_SCOPE")
    pair = parse_release(
        "\f".join(text.split("\f")[:4]), release, (last - timedelta(weeks=1), last)
    )
    pages = [page for page in text.split("\f") if TITLE in " ".join(page.split())]
    if len(pages) != 1:
        raise ValueError("DOL_HISTORY_TABLE_IDENTITY")
    lines = [" ".join(line.split()) for line in pages[0].splitlines()]
    dated = [i for i, line in enumerate(lines) if re.match(rf"^{DAY}\b", line)]
    if not dated:
        raise ValueError("DOL_HISTORY_ROWS_MISSING")
    validate_history_header(pages[0].splitlines()[: dated[0]])
    expected = weeks(first, last)
    rows, claims = [], []
    for i in dated:
        match = ROW.fullmatch(lines[i])
        if not match:
            raise ValueError("DOL_HISTORY_ROW")
        day, level, delta, ma = match.groups()
        day = datetime.strptime(day, "%B %d, %Y").date()
        level, delta = int(level.replace(",", "")), int(delta.replace(",", ""))
        average = Decimal(ma.replace(",", "")) * 1000
        if (
            not 0 < level <= 20000
            or not 0 < average <= 20000000
            or average != average.to_integral_value()
            or average % 250
        ):
            raise ValueError("DOL_HISTORY_VALUE")
        if claims and level - claims[-1] != delta:
            raise ValueError("DOL_HISTORY_DELTA")
        claims.append(level)
        if len(claims) >= 4 and average != sum(claims[-4:]) * 250:
            raise ValueError("DOL_HISTORY_MA4")
        rows.append({"date": day.isoformat(), "value": int(average)})
    if [row["date"] for row in rows] != [day.isoformat() for day in expected]:
        raise ValueError("DOL_HISTORY_COVERAGE")
    if rows[-2:] != pair:
        raise ValueError("DOL_HISTORY_PAIR_PARITY")
    return rows


def capture_snapshot(report):
    """Two bounded official GETs; both entire tables and headline pairs must agree."""
    if report not in REPORTS:
        raise ValueError("DOL_HISTORY_UNADMITTED_REPORT")
    release, first, last = report
    archive_url = dated_archive_url(release)
    archive_pdf = fetch_bounded_pdf(archive_url)
    archive_text = extract_text(archive_pdf, pages=12)
    rows = parse_history(archive_text, release, first, last)
    url = numbered_url(archive_text, release)
    pdf = fetch_bounded_pdf(url)
    captured_at = datetime.now(timezone.utc).isoformat()
    if rows != parse_history(extract_text(pdf, pages=12), release, first, last):
        raise ValueError("DOL_HISTORY_MIRROR_PARITY")
    published_at = datetime.combine(
        release, datetime.strptime("08:30", "%H:%M").time(), tzinfo=ZoneInfo("America/New_York")
    ).isoformat()
    return pdf, {
        "scope": SCOPE,
        "source_url": url,
        "release_date": release.isoformat(),
        "published_at": published_at,
        "retrieved_at": captured_at,
        "sha256": hashlib.sha256(pdf).hexdigest(),
        "bytes": len(pdf),
        "archive_url": archive_url,
        "archive_sha256": hashlib.sha256(archive_pdf).hexdigest(),
        "archive_bytes": len(archive_pdf),
        "mirror_parity": True,
        "point_in_time_certified": False,
        "canonical_ingest_authorized": False,
        "rows": rows,
    }


def coverage(snapshots):
    """Select latest available snapshot by observation date; never erase overlap vintages."""
    points = {}
    vintages = set()
    for snapshot in snapshots:
        if snapshot.get("scope") != SCOPE:
            raise ValueError("DOL_HISTORY_CONTRACT")
        pub = datetime.fromisoformat(snapshot["published_at"])
        if pub.tzinfo is None:
            raise ValueError("DOL_HISTORY_VINTAGE")
        for row in snapshot["rows"]:
            day = date.fromisoformat(row["date"])
            if day > pub.date() or day.weekday() != 5:
                raise ValueError("DOL_HISTORY_FUTURE_DATE")
            key = (day, pub)
            if key in vintages:
                raise ValueError("DOL_HISTORY_DUPLICATE_VINTAGE")
            vintages.add(key)
            if START <= day <= END and (day not in points or pub > points[day][0]):
                points[day] = (pub, row["value"])
    if set(points) != set(weeks(START, END)):
        raise ValueError("DOL_HISTORY_INCOMPLETE")
    return {
        "scope": SCOPE,
        "distinct_weeks": len(points),
        "retained_source_vintages": len(vintages),
        "first": START.isoformat(),
        "last": END.isoformat(),
    }
