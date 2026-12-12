"""Offline reconciliation against independently published annual Table A CSV."""

import csv
import hashlib
import io
import re
from datetime import date
from decimal import Decimal

from scripts.nbp_history_candidate import CURRENCIES, END, START, normalize_history

ARCHIVE_BASE = "https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_"
YEARS = tuple(range(START.year, END.year + 1))
MAX_ARCHIVE_BYTES = 524288


def archive_url(year):
    if year not in YEARS:
        raise ValueError("NBP_ARCHIVE_YEAR")
    return f"{ARCHIVE_BASE}{year}.csv"


def archive_text(raw):
    if not 0 < len(raw) <= MAX_ARCHIVE_BYTES:
        raise ValueError("NBP_ARCHIVE_SIZE")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1250")


def header_columns(header):
    if not header or header[0].strip().lower() != "data":
        raise ValueError("NBP_ARCHIVE_HEADER")
    columns = {}
    for index, name in enumerate(header[1:], 1):
        match = re.fullmatch(r"([1-9][0-9]*)\s*([A-Z]{3})", name.strip())
        if match and match[2] in CURRENCIES:
            code = match[2]
            unit = int(match[1])
            if code in columns or unit not in (1, 10, 100, 1000):
                raise ValueError("NBP_ARCHIVE_CURRENCY_UNIT")
            columns[code] = (index, unit)
    if set(columns) != set(CURRENCIES):
        raise ValueError("NBP_ARCHIVE_CURRENCIES")
    return columns


def archive_date(value):
    value = value.strip()
    if re.fullmatch(r"[0-9]{8}", value):
        value = f"{value[:4]}-{value[4:6]}-{value[6:]}"
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("NBP_ARCHIVE_DATE")
    return date.fromisoformat(value)


def archive_rate(value, unit):
    value = value.strip().replace(",", ".")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,8})?", value):
        raise ValueError("NBP_ARCHIVE_RATE")
    result = Decimal(value) / Decimal(unit)
    if not 0 < result <= 10000:
        raise ValueError("NBP_ARCHIVE_RATE")
    return result


def trim_trailing_blanks(row):
    # CSV producers may append empty fields; never discard a nonempty field.
    result = list(row or [])
    while result and not result[-1].strip():
        result.pop()
    return result


def archive_shape(raw):
    """Sanitized structural diagnostics, with no dates, rates or text values."""
    rows = list(csv.reader(io.StringIO(archive_text(raw)), delimiter=";", strict=True))
    header_width = len(trim_trailing_blanks(rows[0])) if rows else 0
    widths = {}
    nondates = 0
    for row in rows[1:]:
        trimmed = trim_trailing_blanks(row)
        if not trimmed:
            continue
        width = len(trimmed)
        widths[width] = widths.get(width, 0) + 1
        if not re.fullmatch(r"[0-9]{8}|[0-9]{4}-[0-9]{2}-[0-9]{2}", trimmed[0].strip()):
            nondates += 1
    return {"header_width": header_width, "row_width_counts": widths, "nondate_rows": nondates}


def is_archive_metadata(row, header_width):
    # Observed annual CSV metadata has a different width, no date in column one.
    # This is not permission to discard malformed dates or embedded data rows.
    label = row[0].strip()
    return (
        len(row) == header_width - 2
        and len(label) <= 80
        and (not label or any(char.isalpha() for char in label))
        and not any(char.isdigit() for char in label)
    )


def decode_archive(raw, year):
    archive_url(year)
    reader = csv.reader(io.StringIO(archive_text(raw)), delimiter=";", strict=True)
    header = trim_trailing_blanks(next(reader, None))
    columns = header_columns(header)
    tables = {}
    seen = set()
    metadata_count = 0
    trailing_metadata = False
    for original in reader:
        row = trim_trailing_blanks(original)
        if not row:
            continue
        if is_archive_metadata(row, len(header)):
            metadata_count += 1
            if metadata_count > 4:
                raise ValueError("NBP_ARCHIVE_METADATA_COUNT")
            if seen:
                trailing_metadata = True
            continue
        if trailing_metadata or len(row) != len(header):
            raise ValueError("NBP_ARCHIVE_ROW_SHAPE")
        day = archive_date(row[0])
        if day.year != year or day.weekday() >= 5 or day in seen:
            raise ValueError("NBP_ARCHIVE_DATE_DUPLICATE_OR_RANGE")
        seen.add(day)
        if START <= day <= END:
            tables[day] = {
                code: archive_rate(row[index], unit) for code, (index, unit) in columns.items()
            }
    if not tables or len(seen) > 266:
        raise ValueError("NBP_ARCHIVE_COUNT")
    return tables


def reconcile(captures, archives):
    if set(archives) != set(YEARS):
        raise ValueError("NBP_ARCHIVE_INCOMPLETE")
    expected = {}
    for year in YEARS:
        expected.update(decode_archive(archives[year], year))
    result = normalize_history(captures, expected)
    for fact in result["observations"]:
        day = date.fromisoformat(fact["observation_date"])
        code = fact["indicator_code"].removeprefix("DR_RAW_NBP_").removesuffix("PLN_MID")
        if Decimal(fact["value"]) != expected[day][code]:
            raise ValueError("NBP_ARCHIVE_VALUE_CONFLICT")
    result["archive_sha256"] = {
        str(year): hashlib.sha256(archives[year]).hexdigest() for year in YEARS
    }
    result["archive_parity"] = True
    return result
