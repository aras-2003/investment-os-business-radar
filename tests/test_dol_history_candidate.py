import unittest
from datetime import date, timedelta
from unittest.mock import patch

from scripts.dol_history_candidate import END, REPORTS, SCOPE, START, coverage, parse_history, weeks
from scripts.dol_release_capture import MAX_TEXT_CHARS

RELEASE = date(2025, 12, 11)
FIRST = date(2025, 11, 8)
LAST = date(2025, 12, 6)
PAIR = [{"date": "2025-11-29", "value": 200000}, {"date": "2025-12-06", "value": 200000}]
# Deliberately synthetic annual table; independent pair parser has its own tests.
TEXT = """Seasonally Adjusted US Weekly UI Claims (in thousands)
Week Ending  Initial Claims  Change from Prior Week  4-Week Average
Insured Unemployment  Change from Prior Week  4-Week Average  IUR
November 8, 2025  200  0  200.00  1,900  0  1900.00  1.2
November 15, 2025  200  0  200.00  1,900  0  1900.00  1.2
November 22, 2025  200  0  200.00  1,900  0  1900.00  1.2
November 29, 2025  200  0  200.00  1,900  0  1900.00  1.2
December 6, 2025  200  0  200.00
"""


class DOLHistoryTests(unittest.TestCase):
    def test_exact_week_coverage_and_pair(self):
        with patch("scripts.dol_history_candidate.parse_release", return_value=PAIR):
            rows = parse_history(TEXT, RELEASE, FIRST, LAST)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[-2:], PAIR)

    def test_multiline_layout_header_and_swapped_columns(self):
        flat_header = (
            "Week Ending  Initial Claims  Change from Prior Week  4-Week Average\n"
            "Insured Unemployment  Change from Prior Week  4-Week Average  IUR"
        )
        layout = (
            "                Initial     Change    4-Week     Insured       Change    4-Week\n"
            "Week Ending     Claims      from      Average    Unemployment  from      Average   IUR\n"
            "                            Prior                              Prior\n"
            "                            Week                               Week"
        )
        text = TEXT.replace(flat_header, layout)
        self.assertNotEqual(text, TEXT)
        with patch("scripts.dol_history_candidate.parse_release", return_value=PAIR):
            self.assertEqual(parse_history(text, RELEASE, FIRST, LAST)[-2:], PAIR)
            swapped = text.replace("Initial", "Insured").replace("Insured       ", "Initial       ")
            with self.assertRaisesRegex(ValueError, "DOL_HISTORY_HEADER"):
                parse_history(swapped, RELEASE, FIRST, LAST)

    def test_invalid_table_rejected(self):
        for changed in (
            TEXT.replace("Initial Claims", "Other Claims"),
            TEXT.replace("November 22, 2025", "November 23, 2025"),
            TEXT.replace("November 29, 2025", "November 22, 2025"),
            TEXT.replace("December 6, 2025  200  0  200.00", "December 6, 2025  200  0  199.75"),
            TEXT.replace("December 6, 2025  200  0  200.00", "December 6, 2025  200  1  200.00"),
            TEXT + "\f" + TEXT,
            TEXT + "x" * MAX_TEXT_CHARS,
        ):
            with (
                self.subTest(changed=changed[:100]),
                patch("scripts.dol_history_candidate.parse_release", return_value=PAIR),
                self.assertRaises(ValueError),
            ):
                parse_history(changed, RELEASE, FIRST, LAST)

    def test_headline_pair_parity(self):
        with (
            patch("scripts.dol_history_candidate.parse_release", return_value=[]),
            self.assertRaisesRegex(ValueError, "DOL_HISTORY_PAIR_PARITY"),
        ):
            parse_history(TEXT, RELEASE, FIRST, LAST)

    def test_two_snapshots_cover_target_and_keep_vintages(self):
        snapshots = [
            {
                "scope": SCOPE,
                "published_at": release.isoformat() + "T13:30:00+00:00",
                "rows": [{"date": d.isoformat(), "value": 200000} for d in weeks(first, last)],
            }
            for release, first, last in REPORTS
        ]
        result = coverage(snapshots)
        self.assertEqual(result["distinct_weeks"], len(weeks(START, END)))
        self.assertEqual(result["distinct_weeks"], 103)
        self.assertEqual(result["retained_source_vintages"], 108)
        with self.assertRaisesRegex(ValueError, "DOL_HISTORY_INCOMPLETE"):
            coverage(snapshots[:1])
        with self.assertRaisesRegex(ValueError, "DOL_HISTORY_DUPLICATE_VINTAGE"):
            coverage(snapshots + snapshots[:1])

    def test_invalid_window(self):
        with self.assertRaises(ValueError):
            weeks(START + timedelta(days=1), END)
