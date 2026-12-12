"""Pure candidate for one expected NBP Table A publication; no I/O."""

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from scripts.nbp_history_candidate import BASE, CURRENCIES, decode_capture, rate_value


def daily_url(expected_date):
    if type(expected_date) is not date or expected_date.weekday() >= 5:
        raise ValueError("Expected publication date required")
    return f"{BASE}/{expected_date}/{expected_date}/?format=json"


def normalize_daily(raw, expected_date, retrieved_at, url, usd_reference):
    """Compare to independently qualified USD (date, table number, numeric value).

    Expected date comes from the authoritative release calendar, not weekdays.
    The reference must come from the existing USD path for that occurrence.
    Output is candidate evidence, not authorization or a publication timestamp.
    """
    if url != daily_url(expected_date):
        raise ValueError("Unexpected daily source")
    stamp = datetime.fromisoformat(retrieved_at)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("Timezone-aware retrieval required")
    if stamp.astimezone(ZoneInfo("Europe/Warsaw")).date() < expected_date:
        raise ValueError("Future publication")
    tables = decode_capture(raw, expected_date, expected_date, retrieved_at, url)
    if set(tables) != {expected_date}:
        raise ValueError("Expected exactly one dated publication")
    table = tables[expected_date]
    ref_date, ref_number, ref_value = usd_reference
    if (
        ref_date != expected_date
        or ref_number != table["table_number"]
        or rate_value(ref_value) != Decimal(table["rates"]["USD"])
    ):
        raise ValueError("Existing USD qualification mismatch")
    facts = [
        {
            "indicator_code": f"DR_RAW_NBP_{code}PLN_MID",
            "observation_date": expected_date.isoformat(),
            "value": table["rates"][code],
            "unit": f"PLN per 1 {code}",
            "table_number": table["table_number"],
            "source_url": url,
            "capture_sha256": table["capture_sha256"],
            "retrieved_at": retrieved_at,
            "published_at": None,
        }
        for code in CURRENCIES
    ]
    return {
        "scope": "NBP_TABLE_A_DAILY_CANDIDATE",
        "observations": facts,
        "usd_reference_matched": True,
        "canonical_ingest_authorized": False,
        "point_in_time_certified": False,
    }


def rate_value_from_table(table):
    # The shared decoder stores exact decimal strings; never use binary floats.
    from decimal import Decimal

    return Decimal(table["rates"]["USD"])

