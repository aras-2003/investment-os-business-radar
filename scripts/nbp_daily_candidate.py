"""Pure candidate for one expected NBP Table A publication; no I/O."""

import re
from datetime import date, datetime
from decimal import Decimal
from html.parser import HTMLParser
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


class TableAHTML(HTMLParser):
    """Extract release heading and simple three-cell rate rows."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.headings = []
        self.rows = []
        self.heading = None
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "h1":
            self.heading = []
        elif tag == "tr":
            self.row = []
        elif tag == "td" and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.heading is not None:
            self.heading.append(data)
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == "h1" and self.heading is not None:
            self.headings.append(" ".join("".join(self.heading).split()))
            self.heading = None
        elif tag == "td" and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
            self.cell = None


def html_reference(raw, expected_date):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 3_000_000:
        raise ValueError("Invalid HTML capture")
    parser = TableAHTML()
    parser.feed(raw.decode("utf-8"))
    parser.close()
    headings = [
        match
        for heading in parser.headings
        if (
            match := re.fullmatch(
                r"Tabela nr ([0-9]{3}/A/NBP/[0-9]{4}) z dnia ([0-9]{4}-[0-9]{2}-[0-9]{2})",
                heading,
            )
        )
    ]
    if len(headings) != 1 or headings[0][2] != expected_date.isoformat():
        raise ValueError("Ambiguous or stale HTML publication")
    rates = {}
    for row in parser.rows:
        if len(row) < 2:
            continue
        unit = re.fullmatch(r"([1-9][0-9]*) ([A-Z]{3})", row[1])
        if unit is None or unit[2] not in CURRENCIES:
            continue
        code = unit[2]
        multiplier = int(unit[1])
        if (
            code in rates
            or len(row) != 3
            or multiplier != (100 if code == "JPY" else 1)
            or not re.fullmatch(r"[0-9]+,[0-9]{4}", row[2])
        ):
            raise ValueError("Invalid or duplicate HTML currency row")
        rates[code] = rate_value(Decimal(row[2].replace(",", ".")) / multiplier)
    if set(rates) != set(CURRENCIES):
        raise ValueError("Incomplete HTML reference")
    return headings[0][1], rates


def normalize_daily_pair(raw, html, expected_date, retrieved_at, url):
    """Candidate dual-source parity without extra requests or runtime authority."""
    number, reference = html_reference(html, expected_date)
    result = normalize_daily(
        raw, expected_date, retrieved_at, url, (expected_date, number, reference["USD"])
    )
    for fact, code in zip(result["observations"], CURRENCIES, strict=True):
        if Decimal(fact["value"]) != reference[code]:
            raise ValueError("HTML/API currency mismatch")
    result["all_currency_html_api_parity"] = True
    return result
