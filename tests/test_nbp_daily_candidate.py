import json
import unittest
from datetime import date
from decimal import Decimal

from scripts.nbp_daily_candidate import daily_url, normalize_daily, normalize_daily_pair
from scripts.nbp_history_candidate import CURRENCIES

DAY = date(2026, 12, 14)
STAMP = "2026-12-14T12:00:00+01:00"
REF = (DAY, "240/A/NBP/2026", Decimal("4.1"))


def raw_table():
    return {
        "table": "A",
        "no": REF[1],
        "effectiveDate": DAY.isoformat(),
        "rates": [
            {"code": code, "mid": 0.0271 if code == "JPY" else 4.1} for code in (*CURRENCIES, "CAD")
        ],
    }


def candidate(table=None, day=DAY, stamp=STAMP, url=None, reference=REF):
    raw = json.dumps([raw_table() if table is None else table]).encode()
    return normalize_daily(raw, day, stamp, url or daily_url(day), reference)


class NBPDailyTests(unittest.TestCase):
    def test_six_facts_replay_and_units(self):
        result = candidate()
        self.assertEqual(len(result["observations"]), 6)
        self.assertEqual(candidate(), result)
        self.assertTrue(result["usd_reference_matched"])
        self.assertFalse(result["canonical_ingest_authorized"])
        self.assertFalse(result["point_in_time_certified"])
        jpy = result["observations"][4]
        self.assertEqual(jpy["value"], "0.0271")
        self.assertEqual(jpy["unit"], "PLN per 1 JPY")
        self.assertIsNone(jpy["published_at"])
        self.assertEqual(len(jpy["capture_sha256"]), 64)

    def test_invalid_reference(self):
        for ref in (
            (date(2026, 12, 11), REF[1], REF[2]),
            (DAY, "239/A/NBP/2026", REF[2]),
            (DAY, REF[1], Decimal("4.2")),
        ):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                candidate(reference=ref)

    def test_reject_incomplete_duplicate_and_stale(self):
        for fault in ("missing", "duplicate", "stale", "invalid"):
            table = raw_table()
            if fault == "missing":
                table["rates"].pop(2)
            elif fault == "duplicate":
                table["rates"].append(table["rates"][0])
            elif fault == "stale":
                table["effectiveDate"] = "2026-12-11"
            else:
                table["rates"][0]["mid"] = -1
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                candidate(table=table)

    def test_reject_wrong_source_or_time(self):
        with self.assertRaises(ValueError):
            candidate(url="https://example.com/")
        with self.assertRaises(ValueError):
            candidate(stamp="2026-12-14T12:00:00")
        with self.assertRaises(ValueError):
            candidate(stamp="2026-12-13T23:00:00+01:00")
        with self.assertRaises(ValueError):
            daily_url(date(2026, 12, 12))


def html_table():
    rows = []
    for code in CURRENCIES:
        unit = 100 if code == "JPY" else 1
        value = "2,7100" if code == "JPY" else "4,1000"
        rows.append(f"<tr><td>Name</td><td>{unit} {code}</td><td>{value}</td></tr>")
    return f"<h1>Tabela nr {REF[1]} z dnia {DAY}</h1><table>{''.join(rows)}</table>".encode()


class NBPDailyPairTests(unittest.TestCase):
    def pair(self, html):
        return normalize_daily_pair(
            json.dumps([raw_table()]).encode(), html, DAY, STAMP, daily_url(DAY)
        )

    def test_exact_parity(self):
        result = self.pair(html_table())
        self.assertTrue(result["all_currency_html_api_parity"])
        self.assertEqual(len(result["observations"]), 6)
        self.assertFalse(result["canonical_ingest_authorized"])

    def test_reject_html_mismatch(self):
        source = html_table()
        for bad in (
            source.replace(b"2,7100", b"2,7200"),
            source.replace(b"100 JPY", b"1 JPY"),
            source.replace(b"1 CNY", b"1 CAD"),
            source.replace(b"1 CHF", b"1 USD"),
            source.replace(b"2026-12-14", b"2026-12-11"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.pair(bad)
