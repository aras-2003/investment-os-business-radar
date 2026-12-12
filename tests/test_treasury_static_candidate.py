"""Static nominal feed candidate, tested offline against synthetic legacy shape."""

import re
import unittest
from datetime import date, timedelta
from decimal import Decimal
from xml.etree import ElementTree as ET

FIELDS = ("BC_3MONTH", "BC_2YEAR", "BC_10YEAR", "BC_30YEAR")
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
PATH = "./LIST_G_WEEK_OF_MONTH/G_WEEK_OF_MONTH/LIST_G_NEW_DATE/G_NEW_DATE"


def legacy_date(raw):
    match = re.fullmatch(r"([0-9]{2})-([A-Z]{3})-([0-9]{2})", raw)
    if not match or match[2] not in MONTHS:
        raise ValueError("Invalid date")
    year = int(match[3])
    return date(2000 + year if year < 70 else 1900 + year, MONTHS.index(match[2]) + 1, int(match[1]))


def read_value(nodes):
    if len(nodes) > 1:
        raise ValueError("Ambiguous maturity")
    raw = (nodes[0].text or "").strip() if nodes else ""
    if not raw:
        return None
    if not re.fullmatch(r"-?[0-9]+(?:[.][0-9]+)?", raw):
        raise ValueError("Invalid yield")
    value = Decimal(raw)
    if not Decimal("-20") <= value <= Decimal("50"):
        raise ValueError("Yield outside approved range")
    return value


def parse_static(payload, retrieved_day):
    """Parse once into four aligned nominal observations, no writes or publication claims."""
    if not payload or len(payload) > 1_000_000:
        raise ValueError("Invalid body size")
    xml = payload.decode("utf-8-sig")
    if "\x00" in xml or re.search(r"<!\s*(?:DOCTYPE|ENTITY)", xml, re.IGNORECASE):
        raise ValueError("Unsafe XML")
    root = ET.fromstring(xml)
    if root.tag != "QR_BC_CM":
        raise ValueError("Unexpected root")
    records = {}
    for item in root.findall(PATH):
        dates = item.findall("BID_CURVE_DATE")
        if len(dates) != 1:
            raise ValueError("Invalid date field")
        day = legacy_date(dates[0].text or "")
        if day in records or not retrieved_day - timedelta(days=62) <= day <= retrieved_day:
            raise ValueError("Future, duplicate or stale observation")
        records[day] = tuple(
            read_value(item.findall(f"LIST_G_BC_CAT/G_BC_CAT/{field}")) for field in FIELDS
        )
    if not records or any(all(row[i] is None for row in records.values()) for i in range(4)):
        raise ValueError("Missing complete series capture")
    return tuple(sorted(records.items()))


def fixture(day="02-FEB-24", short="4.25", long="3.75", duplicate=False):
    row = (
        f"<G_NEW_DATE><BID_CURVE_DATE>{day}</BID_CURVE_DATE>"
        "<LIST_G_BC_CAT><G_BC_CAT>"
        f"<BC_3MONTH>{short}</BC_3MONTH><BC_2YEAR>4</BC_2YEAR>"
        f"<BC_10YEAR>{long}</BC_10YEAR><BC_30YEAR>4.5</BC_30YEAR>"
        "</G_BC_CAT></LIST_G_BC_CAT></G_NEW_DATE>"
    )
    return (
        "<QR_BC_CM><LIST_G_WEEK_OF_MONTH><G_WEEK_OF_MONTH><LIST_G_NEW_DATE>"
        + row * (2 if duplicate else 1)
        + "</LIST_G_NEW_DATE></G_WEEK_OF_MONTH></LIST_G_WEEK_OF_MONTH></QR_BC_CM>"
    ).encode()


class StaticTreasuryTest(unittest.TestCase):
    def parse(self, payload):
        return parse_static(payload, date(2024, 2, 5))

    def test_exact_nominal_shape(self):
        expected = (
            (date(2024, 2, 2), tuple(map(Decimal, ("4.25", "4", "3.75", "4.5")))),
        )
        self.assertEqual(self.parse(fixture()), expected)

    def test_deterministic_replay(self):
        payload = fixture()
        self.assertEqual(self.parse(payload), self.parse(payload))

    def test_missing_is_not_zero(self):
        self.assertIsNone(read_value([]))
        self.assertEqual(self.parse(fixture(short="0"))[0][1][0], Decimal("0"))
        with self.assertRaises(ValueError):
            self.parse(fixture(short=""))

    def test_reject_bad_observations(self):
        for payload in (
            fixture(day="30-FEB-24"),
            fixture(day="06-FEB-24"),
            fixture(day="01-NOV-23"),
            fixture(duplicate=True),
            fixture(long="NaN"),
            fixture(short="50.01"),
            fixture(short="-20.01"),
            b"<feed/>",
            b"<!DOCTYPE QR_BC_CM><QR_BC_CM/>",
        ):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.parse(payload)
