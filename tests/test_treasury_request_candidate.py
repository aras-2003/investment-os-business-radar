"""Offline Treasury request contract candidate; not an admitted runtime adapter."""

import unittest
from datetime import date
from urllib.parse import parse_qs, urlsplit

ENDPOINT = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"


def candidate_month_url(year: int, month: int, as_of: date) -> str:
    """Build only a fixed, bounded nominal yield-curve request."""
    if type(year) is not int or type(month) is not int:
        raise ValueError("Expected integer year and month")
    period = date(year, month, 1)
    if year < 1990 or period > as_of.replace(day=1):
        raise ValueError("Month outside source or as-of scope")
    return (
        f"{ENDPOINT}?data=daily_treasury_yield_curve"
        f"&field_tdr_date_value_month={year:04d}{month:02d}"
    )


class TreasuryRequestCandidateTest(unittest.TestCase):
    def test_fixed_source_and_month(self):
        parts = urlsplit(candidate_month_url(2024, 2, date(2024, 3, 1)))
        self.assertEqual(parts.scheme, "https")
        self.assertEqual(parts.netloc, "home.treasury.gov")
        self.assertEqual(parts.path, urlsplit(ENDPOINT).path)
        self.assertEqual(
            parse_qs(parts.query),
            {
                "data": ["daily_treasury_yield_curve"],
                "field_tdr_date_value_month": ["202402"],
            },
        )

    def test_first_and_current_month(self):
        self.assertTrue(candidate_month_url(1990, 1, date(2024, 3, 1)).endswith("199001"))
        self.assertTrue(candidate_month_url(2024, 3, date(2024, 3, 1)).endswith("202403"))

    def test_reject_out_of_scope_or_invalid(self):
        for year, month in [(1989, 12), (2024, 4), (2024, 0), (2024, 13)]:
            with self.subTest(year=year, month=month):
                with self.assertRaises(ValueError):
                    candidate_month_url(year, month, date(2024, 3, 1))

    def test_reject_noninteger_inputs(self):
        for year, month in [("2024", 2), (2024, "2"), (True, 2), (2024, 2.0)]:
            with self.subTest(year=year, month=month):
                with self.assertRaises(ValueError):
                    candidate_month_url(year, month, date(2024, 3, 1))


if __name__ == "__main__":
    unittest.main()
