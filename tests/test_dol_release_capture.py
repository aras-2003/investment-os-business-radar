import hashlib
import unittest
from datetime import date
from unittest.mock import patch

from scripts.dol_release_capture import (
    capture,
    capture_dated,
    dated_archive_url,
    fetch_bounded_pdf,
    numbered_url,
    parse_release,
    validate_pdf,
    validate_url,
)

RELEASE = date(2024, 1, 18)
DATES = (date(2024, 1, 6), date(2024, 1, 13))
URL = "https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20240001.pdf"
# Synthetic values; the second moving-average row is deliberately a different series.
TEXT = """News Release
8:30 A.M. (Eastern) Thursday, January 18, 2024
UNEMPLOYMENT INSURANCE WEEKLY CLAIMS
SEASONALLY ADJUSTED DATA
In the week ending January 13, the advance figure for seasonally adjusted initial claims was 120,000,
a decrease of 2,000 from the previous week's revised level.
The 4-week moving average was 124,000, an increase of 500 from the previous week's revised average.
The advance seasonally adjusted insured unemployment rate was 1.0 percent.
\f
UNADJUSTED DATA
\f
Synthetic page three
\f
UNEMPLOYMENT INSURANCE DATA FOR REGULAR STATE PROGRAMS
WEEK ENDING       January 13      January 6    Change     December 30    Prior Year1
Initial Claims (SA)  120,000  122,000  -2,000  128,000  130,000
Initial Claims (NSA)  130,000  140,000  -10,000  125,000  135,000
4-Wk Moving Average (SA)  124,000  123,500  +500  125,000  129,000
WEEK ENDING       January 6     December 30     Change     December 23    Prior Year1
Insured Unemployment (SA)  1,800,000  1,900,000  -100,000  1,800,000  1,900,000
4-Wk Moving Average (SA)  1,800,000  1,900,000  -100,000  1,800,000  1,900,000
"""
EXPECTED = [{"date": "2024-01-06", "value": 123500}, {"date": "2024-01-13", "value": 124000}]


class DOLReleaseTests(unittest.TestCase):
    def test_exact_pair_and_year_boundary(self):
        self.assertEqual(parse_release(TEXT, RELEASE, DATES), EXPECTED)
        self.assertEqual(parse_release(TEXT, RELEASE, DATES), EXPECTED)

    def test_fail_closed(self):
        for changed in (
            TEXT.replace("January 18, 2024", "January 11, 2024"),
            TEXT.replace("January 13      January 6", "January 20      January 6"),
            TEXT.replace("Initial Claims (NSA)", "Different series"),
            TEXT.replace("124,000  123,500  +500", "124,000  123,500  +501"),
            TEXT.replace("average was 124,000", "average was 125,000"),
            TEXT.replace("4-Wk Moving Average (SA)  124,000", "Other Average  124,000"),
            TEXT.replace("Prior Year1", "Unexpected column"),
            TEXT.replace(
                "4-Wk Moving Average (SA)  124,000  123,500  +500  125,000  129,000",
                "4-Wk Moving Average (SA)  124,000  123,500  +500  125,000  129,000\n"
                "4-Wk Moving Average (SA)  124,000  123,500  +500  125,000  129,000",
            ),
        ):
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError):
                    parse_release(changed, RELEASE, DATES)

    def test_wrong_expected_scope(self):
        with self.assertRaises(ValueError):
            parse_release(TEXT, RELEASE, tuple(reversed(DATES)))
        with self.assertRaises(ValueError):
            parse_release(TEXT, RELEASE, DATES[:1])

    def test_source_scope(self):
        validate_url(URL)
        for url in (
            "https://www.dol.gov/ui/data.pdf",
            URL + "?x=1",
            URL + "#page=1",
            URL.replace("www.dol.gov", "example.com"),
            URL.replace("https:", "http:"),
            URL.replace("20240001", "2024"),
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    validate_url(url)

    def test_pdf_bounds(self):
        for pdf in (b"", b"<html>not a PDF</html>", b"%PDF-" + b"0" * (4 * 1024 * 1024)):
            with self.assertRaises(ValueError):
                validate_pdf(pdf)

    def test_receipt_binds_pdf_and_pair_without_database_write(self):
        pdf = b"%PDF-1.7 synthetic"
        with patch("scripts.dol_release_capture.extract_text", return_value=TEXT):
            evidence = capture(URL, RELEASE, DATES, pdf=pdf)
        self.assertEqual(evidence["rows"], EXPECTED)
        self.assertEqual(evidence["sha256"], hashlib.sha256(pdf).hexdigest())
        self.assertEqual(evidence["source_url"], URL)
        self.assertEqual(evidence["status"], "LOCAL_FIXTURE_NOT_LIVE_EVIDENCE")
        with (
            patch("scripts.dol_release_capture.fetch_pdf", return_value=pdf),
            patch("scripts.dol_release_capture.extract_text", return_value=TEXT),
        ):
            live = capture(URL, RELEASE, DATES)
        self.assertEqual(live["status"], "CAPTURED_NOT_INGESTED")

    def test_dated_resolution_and_pair_parity(self):
        archive = b"%PDF-1.7 synthetic archive"
        numbered = b"%PDF-1.7 synthetic numbered"
        archive_text = TEXT + "\fRelease Number: USDL 24-0001-NAT\n"
        with (
            patch(
                "scripts.dol_release_capture.fetch_bounded_pdf", side_effect=[archive, numbered]
            ) as fetch,
            patch("scripts.dol_release_capture.extract_text", side_effect=[archive_text, TEXT]),
        ):
            result = capture_dated(RELEASE, DATES)
        self.assertEqual(fetch.call_args_list[0].args, (dated_archive_url(RELEASE),))
        self.assertEqual(fetch.call_args_list[1].args, (URL,))
        self.assertEqual(result["source_url"], URL)
        self.assertEqual(result["rows"], EXPECTED)
        self.assertEqual(result["sha256"], hashlib.sha256(numbered).hexdigest())
        self.assertEqual(result["archive_discovery"]["sha256"], hashlib.sha256(archive).hexdigest())
        self.assertTrue(result["archive_discovery"]["pair_parity"])

    def test_dated_scope_and_number(self):
        self.assertEqual(dated_archive_url(RELEASE), "https://oui.doleta.gov/press/2024/011824.pdf")
        for value in (
            "",
            "Release Number: USDL 23-0001-NAT",
            "Release Number: USDL 24-0001-NAT\nRelease Number: USDL 24-0002-NAT",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                numbered_url(value, RELEASE)
        for url in (
            "https://oui.doleta.gov/press/2024/011823.pdf",
            "https://oui.doleta.gov/press/2024/023124.pdf",
            "https://oui.doleta.gov/press/2024/011824.pdf?x=1",
            "https://example.com/press/2024/011824.pdf",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                fetch_bounded_pdf(url)

    def test_mirror_conflict_fails_closed(self):
        pdf = b"%PDF-1.7 synthetic"
        archive_text = TEXT + "\fRelease Number: USDL 24-0001-NAT\n"
        mismatch = TEXT.replace("123,500  +500", "123,000  +1,000")
        with (
            patch("scripts.dol_release_capture.fetch_bounded_pdf", return_value=pdf),
            patch("scripts.dol_release_capture.extract_text", side_effect=[archive_text, mismatch]),
            self.assertRaisesRegex(ValueError, "DOL_ARCHIVE_MIRROR_PAIR_MISMATCH"),
        ):
            capture_dated(RELEASE, DATES)
