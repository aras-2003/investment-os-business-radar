"""Offline NBP Table A history and daily normalization. No network or DB effects."""

import hashlib
import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal

CURRENCIES = ("USD", "EUR", "GBP", "CHF", "JPY", "CNY")
BASE = "https://api.nbp.pl/api/exchangerates/tables/a"
START = date(2024, 12, 12)
END = date(2026, 12, 11)
MAX_BYTES = 524288
SCOPE = "NBP_TABLE_A_HISTORY_CANDIDATE"


def request_plan(start=START, end=END):
    # Inclusive windows, at most 93 calendar dates and no overlaps.
    if not START <= start <= end <= END:
        raise ValueError("Outside approved two-year history")
    result = []
    while start <= end:
        stop = min(start + timedelta(days=92), end)
        result.append((start, stop, f"{BASE}/{start}/{stop}/?format=json"))
        start = stop + timedelta(days=1)
    return result


def unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def rate_value(value):
    if type(value) not in (int, Decimal):
        raise ValueError("Invalid numeric rate")
    number = Decimal(value)
    if not number.is_finite() or not 0 < number <= 10000:
        raise ValueError("Out-of-range rate")
    if number.as_tuple().exponent < -8:
        raise ValueError("Unexpected rate precision")
    return number


def decode_capture(raw, start, end, retrieved_at, url):
    if not 0 < len(raw) <= MAX_BYTES or not 0 <= (end - start).days <= 92:
        raise ValueError("Invalid capture size or interval")
    if url != f"{BASE}/{start}/{end}/?format=json":
        raise ValueError("Unexpected source")
    stamp = datetime.fromisoformat(retrieved_at)
    if stamp.tzinfo is None or stamp.utcoffset() is None or stamp.date() < end:
        raise ValueError("Invalid retrieval timestamp")
    tables = json.loads(raw, parse_float=Decimal, object_pairs_hook=unique_object)
    if not isinstance(tables, list) or not 0 < len(tables) <= 93:
        raise ValueError("Invalid table count")
    result = {}
    capture_sha = hashlib.sha256(raw).hexdigest()
    for table in tables:
        day = date.fromisoformat(table["effectiveDate"])
        number = re.fullmatch(r"([0-9]{3})/A/NBP/([0-9]{4})", table["no"])
        if (
            table["table"] != "A"
            or not start <= day <= end
            or day.weekday() >= 5
            or day in result
            or number is None
            or int(number[2]) != day.year
            or not 1 <= int(number[1]) <= 266
        ):
            raise ValueError("Invalid or duplicate Table A publication")
        rates = table["rates"]
        if not isinstance(rates, list) or not 6 <= len(rates) <= 100:
            raise ValueError("Invalid rates cardinality")
        codes = set()
        selected = {}
        for rate in rates:
            code = rate["code"]
            if not isinstance(code, str) or not re.fullmatch(r"[A-Z]{3}", code):
                raise ValueError("Invalid currency code")
            if code in codes:
                raise ValueError("Duplicate currency")
            codes.add(code)
            if code in CURRENCIES:
                selected[code] = str(rate_value(rate["mid"]))
        if set(selected) != set(CURRENCIES):
            raise ValueError("Missing selected currency")
        result[day] = {
            "table_number": table["no"],
            "sequence": int(number[1]),
            "rates": selected,
            "source_url": url,
            "capture_sha256": capture_sha,
            "retrieved_at": retrieved_at,
        }
    return result


def normalize_history(captures, expected_dates, start=START, end=END):
    """Expected dates must come from separately reviewed official archive evidence."""
    plan = request_plan(start, end)
    if len(captures) != len(plan):
        raise ValueError("Incomplete capture plan")
    expected = set(expected_dates)
    if not expected or any(not start <= day <= end for day in expected):
        raise ValueError("Invalid publication calendar")
    tables = {}
    for (first, last, url), (raw, stamp) in zip(plan, captures, strict=True):
        tables.update(decode_capture(raw, first, last, stamp, url))
    if set(tables) != expected:
        raise ValueError("Publication coverage mismatch")
    previous = None
    facts = []
    for day, table in sorted(tables.items()):
        if previous is not None:
            prior_day, sequence = previous
            required = sequence + 1 if prior_day.year == day.year else 1
            if table["sequence"] != required:
                raise ValueError("Publication sequence gap")
        previous = day, table["sequence"]
        for code in CURRENCIES:
            facts.append(
                {
                    "indicator_code": f"DR_RAW_NBP_{code}PLN_MID",
                    "observation_date": day.isoformat(),
                    "value": table["rates"][code],
                    "unit": f"PLN per 1 {code}",
                    "table_number": table["table_number"],
                    "source_url": table["source_url"],
                    "capture_sha256": table["capture_sha256"],
                    "retrieved_at": table["retrieved_at"],
                    "published_at": None,
                }
            )
    return {
        "scope": SCOPE,
        "algorithm_version": "1.0.0",
        "publication_count": len(tables),
        "observations": facts,
        "canonical_ingest_authorized": False,
        "point_in_time_certified": False,
    }
