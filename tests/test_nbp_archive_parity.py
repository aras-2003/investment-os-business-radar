import unittest
from datetime import date
from decimal import Decimal

from scripts.nbp_archive_parity import decode_archive, header_columns

HEADER = "data;1USD;1EUR;1GBP;1CHF;100JPY;1CNY;1CAD;nr tabeli"
ROW = "20251231;4,1000;4,2000;5,0000;4,3000;2,7100;0,5500;2,8000;251/A/NBP/2025"


def capture(rows):
    return ("\n".join([HEADER, *rows]) + "\n").encode("cp1250")


class ArchiveTests(unittest.TestCase):
    def test_exact_unit_normalization(self):
        tables = decode_archive(capture([ROW]), 2025)
        self.assertEqual(len(tables), 1)
        self.assertEqual(tables[date(2025, 12, 31)]["JPY"], Decimal("0.0271"))
        self.assertEqual(tables[date(2025, 12, 31)]["USD"], Decimal("4.1000"))

    def test_trailing_empty_columns_are_not_currency_values(self):
        raw = (HEADER + ";\n" + ROW + ";;\n").encode("cp1250")
        self.assertEqual(decode_archive(raw, 2025), decode_archive(capture([ROW]), 2025))

    def test_metadata_shape_is_not_a_daily_observation(self):
        summary = "minimum;4,1000;4,2000;5,0000;4,3000;2,7100;0,5500"
        self.assertEqual(
            decode_archive(capture([ROW, summary]), 2025),
            decode_archive(capture([ROW]), 2025),
        )
        with self.assertRaises(ValueError):
            decode_archive(capture([ROW, summary, ROW.replace("20251231", "20251230")]), 2025)
        with self.assertRaises(ValueError):
            decode_archive(capture([ROW, *([summary] * 5)]), 2025)
        with self.assertRaises(ValueError):
            decode_archive(capture([ROW, summary.replace("minimum", "20251230")]), 2025)

    def test_reject_duplicate_invalid_and_wrong_year(self):
        for rows in (
            [ROW, ROW],
            [ROW.replace("4,1000", "-4,1000")],
            [ROW.replace("20251231", "20241231")],
            [ROW.replace("20251231", "20251228")],
            [ROW.rsplit(";", 1)[0]],
        ):
            with self.assertRaises(ValueError):
                decode_archive(capture(rows), 2025)

    def test_unit_header_required(self):
        for header in (
            HEADER.replace("100JPY", "JPY"),
            HEADER.replace("100JPY", "7JPY"),
            HEADER + ";1USD",
        ):
            with self.assertRaises(ValueError):
                header_columns(header.split(";"))
