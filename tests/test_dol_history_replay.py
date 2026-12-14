import base64
import unittest
from unittest.mock import patch

from scripts.dol_history_candidate import weeks
from scripts.dol_history_replay import CAPTURES, decode_original, row_digest, sha256

RAW = b"%PDF-1.7 synthetic"
REPORT, URL, _, _, _ = CAPTURES[0]
ROWS = [{"date": day.isoformat(), "value": 200000} for day in weeks(REPORT[1], REPORT[2])]
EXPECTED = (REPORT, URL, len(RAW), sha256(RAW), row_digest(ROWS))
ENCODED = base64.b64encode(RAW) + b"\n"


class DOLHistoryReplayTests(unittest.TestCase):
    def test_exact_input_and_parsed_digest(self):
        with (
            patch("scripts.dol_history_replay.extract_text", return_value="fixture"),
            patch("scripts.dol_history_replay.numbered_url", return_value=URL),
            patch("scripts.dol_history_replay.parse_history", return_value=ROWS),
        ):
            raw, snapshot = decode_original(ENCODED, EXPECTED)
        self.assertEqual(raw, RAW)
        self.assertEqual(snapshot["rows_sha256"], row_digest(ROWS))
        self.assertFalse(snapshot["point_in_time_certified"])
        self.assertFalse(snapshot["canonical_ingest_authorized"])

    def test_size_and_modified_original_rejected_before_parser(self):
        for changed in (
            ENCODED[:-1],
            base64.b64encode(RAW.replace(b"synthetic", b"modified!")) + b"\n",
        ):
            with (
                self.subTest(changed=changed),
                patch("scripts.dol_history_replay.extract_text") as extract,
                self.assertRaises(ValueError),
            ):
                decode_original(changed, EXPECTED)
            extract.assert_not_called()

    def test_mirror_identity_and_parsed_rows_rejected(self):
        for url, rows in (
            (URL + "?different", ROWS),
            (URL, ROWS[:-1] + [{"date": ROWS[-1]["date"], "value": 200250}]),
        ):
            with (
                self.subTest(url=url),
                patch("scripts.dol_history_replay.extract_text", return_value="fixture"),
                patch("scripts.dol_history_replay.numbered_url", return_value=url),
                patch("scripts.dol_history_replay.parse_history", return_value=rows),
                self.assertRaises(ValueError),
            ):
                decode_original(ENCODED, EXPECTED)
