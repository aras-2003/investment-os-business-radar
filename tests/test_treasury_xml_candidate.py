"""Offline Treasury XML-to-observation candidate; not an admitted runtime parser."""

import re
import unittest
from datetime import date
from decimal import Decimal
from xml.etree import ElementTree as ET

ATOM = "http://www.w3.org/2005/Atom"
DATA = "http://schemas.microsoft.com/ado/2007/08/dataservices"
META = "http://schemas.microsoft.com/ado/2007/08/dataservices/metadata"
NS = {"a": ATOM, "d": DATA, "m": META}
FIELDS = {"3M": "BC_3MONTH", "2Y": "BC_2YEAR", "10Y": "BC_10YEAR", "30Y": "BC_30YEAR"}
MAX_BYTES = 1_000_000  # Candidate offline budget, not measured provider maximum.


def one_field(properties, name):
    """Reject missing or ambiguous schema fields."""
    nodes = properties.findall(f"d:{name}", NS)
    if len(nodes) != 1 or len(nodes[0]):
        raise ValueError(f"Invalid field: {name}")
    return nodes[0]


def yield_value(node):
    """Preserve provider nulls; never turn missing yield into zero."""
    raw = (node.text or "").strip()
    null = node.get(f"{{{META}}}null")
    if null not in (None, "true", "false"):
        raise ValueError("Invalid null marker")
    if null == "true" and raw:
        raise ValueError("Contradictory null value")
    if not raw:
        return None
    if not re.fullmatch(r"[+-]?[0-9]{1,6}(?:\.[0-9]{1,12})?", raw):
        raise ValueError("Invalid decimal yield")
    value = Decimal(raw)
    if not Decimal("-20") <= value <= Decimal("50"):
        raise ValueError("Treasury QA range")
    return value


def parse_candidate(payload: bytes, month: date, as_of: date):
    """Return ordered typed observations scoped to a single requested month."""
    if len(payload) > MAX_BYTES or month.day != 1 or month > as_of:
        raise ValueError("Invalid payload size or requested scope")
    xml = payload.decode("utf-8-sig")
    if "\x00" in xml or re.search(r"<!\s*(?:DOCTYPE|ENTITY)", xml, re.IGNORECASE):
        raise ValueError("Forbidden XML declaration")
    root = ET.fromstring(xml)
    if root.tag != f"{{{ATOM}}}feed":
        raise ValueError("Unexpected root")
    if any(link.get("rel") == "next" for link in root.findall("a:link", NS)):
        raise ValueError("Unexpected pagination for monthly scope")
    records = {}
    for entry in root.findall("a:entry", NS):
        properties = entry.findall("a:content/m:properties", NS)
        if len(properties) != 1:
            raise ValueError("Invalid entry properties")
        props = properties[0]
        raw_date = one_field(props, "NEW_DATE").text or ""
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T00:00:00(?:Z)?", raw_date):
            raise ValueError("Unexpected observation date format")
        day = date.fromisoformat(raw_date[:10])
        if day.replace(day=1) != month or day > as_of or day in records:
            raise ValueError("Duplicate or out-of-scope observation")
        records[day] = tuple(yield_value(one_field(props, name)) for name in FIELDS.values())
        if len(records) > 31:
            raise ValueError("Monthly row budget exceeded")
    return tuple((day, records[day]) for day in sorted(records))


def synthetic_entry(day="2024-02-02", short="4.25", long="3.75"):
    return (
        "<entry><content><m:properties>"
        f"<d:NEW_DATE>{day}T00:00:00</d:NEW_DATE>"
        f"<d:BC_3MONTH>{short}</d:BC_3MONTH>"
        "<d:BC_2YEAR>4.00</d:BC_2YEAR>"
        f"<d:BC_10YEAR>{long}</d:BC_10YEAR>"
        '<d:BC_30YEAR m:null="true"/>'
        "</m:properties></content></entry>"
    )


def feed(*entries):
    return (
        f'<feed xmlns="{ATOM}" xmlns:d="{DATA}" xmlns:m="{META}">' + "".join(entries) + "</feed>"
    ).encode()


class TreasuryXmlCandidateTest(unittest.TestCase):
    def parse(self, payload):
        return parse_candidate(payload, date(2024, 2, 1), date(2024, 2, 10))

    def test_exact_decimal_and_null(self):
        expected = ((date(2024, 2, 2), (Decimal("4.25"), Decimal("4.00"), Decimal("3.75"), None)),)
        self.assertEqual(self.parse(feed(synthetic_entry())), expected)

    def test_order_and_replay(self):
        first, second = synthetic_entry(), synthetic_entry(day="2024-02-03")
        self.assertEqual(self.parse(feed(first, second)), self.parse(feed(second, first)))

    def test_zero_and_empty_are_distinct(self):
        values = self.parse(feed(synthetic_entry(short="0", long="")))[0][1]
        self.assertEqual(values[0], Decimal("0"))
        self.assertIsNone(values[2])

    def test_duplicate_and_out_of_scope(self):
        first = synthetic_entry()
        for payload in [
            feed(first, first),
            feed(synthetic_entry(day="2024-01-31")),
            feed(synthetic_entry(day="2024-02-11")),
        ]:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.parse(payload)

    def test_bad_values_and_schema(self):
        first = synthetic_entry()
        for payload in [
            feed(synthetic_entry(short="NaN")),
            feed(synthetic_entry(short="-20.01")),
            feed(synthetic_entry(long="50.01")),
            feed(first.replace("<d:BC_2YEAR>4.00</d:BC_2YEAR>", "")),
            feed(first.replace('m:null="true"/>', 'm:null="true">1</d:BC_30YEAR>')),
            b"<html/>",
            b"<!DOCTYPE feed><feed/>",
            b"x" * (MAX_BYTES + 1),
        ]:
            with self.subTest(size=len(payload)), self.assertRaises(ValueError):
                self.parse(payload)

    def test_monthly_feed_rejects_pagination(self):
        payload = feed(synthetic_entry()).replace(
            b"</feed>", b\'<link rel="next" href="https://example.invalid/"/></feed>\'
        )
        with self.assertRaises(ValueError):
            self.parse(payload)

    def test_empty_feed_has_no_observations(self):
        self.assertEqual(self.parse(feed()), ())

    def test_malformed_xml(self):
        with self.assertRaises(ET.ParseError):
            self.parse(b"<feed>")


if __name__ == "__main__":
    unittest.main()
