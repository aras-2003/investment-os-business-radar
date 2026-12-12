import json
import unittest
from datetime import date, timedelta
from decimal import Decimal

from scripts.nbp_history_candidate import (
    CURRENCIES,
    END,
    START,
    decode_capture,
    normalize_history,
    rate_value,
    request_plan,
)

STAMP = "2026-12-12T18:00:00+00:00"


def publications(start, end):
    return [
        start + timedelta(days=offset)
        for offset in range((end - start).days + 1)
        if (start + timedelta(days=offset)).weekday() < 5
    ]


def fixture(day, number):
    return {
        "table": "A",
        "no": f"{number:03}/A/NBP/{day.year}",
        "effectiveDate": day.isoformat(),
        "rates": [
            {"code": code, "currency": code, "mid": 0.0271 if code == "JPY" else 4.1}
            for code in (*CURRENCIES, "CAD")
        ],
    }


def captures():
    days = publications(START, END)
    numbered = {}
    for day in days:
        first = date(day.year, 1, 1)
        numbered[day] = fixture(day, len(publications(first, day)))
    return [
        (json.dumps([numbered[d] for d in days if a <= d <= b]).encode(), STAMP)
        for a, b, _ in request_plan()
    ]


class NBPHistoryTests(unittest.TestCase):
    def test_exact_two_year_plan(self):
        plan = request_plan()
        self.assertEqual(len(plan), 8)
        self.assertEqual(plan[0][0], START)
        self.assertEqual(plan[-1][1], END)
        for a, b, _ in plan:
            self.assertLessEqual((b - a).days, 92)
        for left, right in zip(plan, plan[1:]):
            self.assertEqual(left[1] + timedelta(days=1), right[0])
        with self.assertRaises(ValueError):
            request_plan(START - timedelta(days=1), END)

    def test_normalization_and_replay(self):
        raw = captures()
        dates = publications(START, END)
        result = normalize_history(raw, dates)
        self.assertEqual(result["publication_count"], len(dates))
        self.assertEqual(len(result["observations"]), len(dates) * 6)
        self.assertFalse(result["canonical_ingest_authorized"])
        self.assertFalse(result["point_in_time_certified"])
        self.assertEqual(normalize_history(raw, dates), result)
        jpy = result["observations"][4]
        self.assertEqual(jpy["indicator_code"], "DR_RAW_NBP_JPYPLN_MID")
        self.assertEqual(jpy["unit"], "PLN per 1 JPY")
        self.assertEqual(jpy["value"], "0.0271")
        self.assertEqual(len(jpy["capture_sha256"]), 64)
        self.assertIsNone(jpy["published_at"])

    def test_missing_table_currency_and_sequence(self):
        for fault in ("date", "currency", "duplicate", "sequence", "wrong_year", "weekend"):
            rows = captures()
            tables = json.loads(rows[0][0])
            if fault == "date":
                tables.pop(2)
            elif fault == "currency":
                tables[0]["rates"].pop(0)
            elif fault == "duplicate":
                tables[0]["rates"].append(tables[0]["rates"][0])
            elif fault == "sequence":
                tables[2]["no"] = "999/A/NBP/2024"
            elif fault == "wrong_year":
                tables[0]["no"] = "001/A/NBP/2023"
            else:
                tables[0]["effectiveDate"] = "2024-12-14"
            rows[0] = json.dumps(tables).encode(), STAMP
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                normalize_history(rows, publications(START, END))

    def test_reject_invalid_values_and_metadata(self):
        for value in (True, "4.2", 0, -1, Decimal("NaN"), Decimal("Infinity")):
            with self.assertRaises(ValueError):
                rate_value(value)
        a, b, url = request_plan()[0]
        raw, stamp = captures()[0]
        with self.assertRaises(ValueError):
            decode_capture(raw, a, b, stamp, "https://example.com/")
        with self.assertRaises(ValueError):
            decode_capture(raw, a, b, "2024-01-01", url)
        with self.assertRaises(ValueError):
            decode_capture(b'{"table":"A","table":"B"}', a, b, stamp, url)
