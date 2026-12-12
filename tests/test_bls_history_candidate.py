import json
import unittest

from scripts.bls_history_candidate import (
    END,
    KNOWN_GAP,
    PAYROLL,
    SERIES,
    WINDOWS,
    make_candidate,
    month_end,
    months,
    request_plan,
)

STAMP = "2026-12-12T18:00:00+00:00"


def fixture(start, end):
    rows = []
    for code in SERIES:
        data = []
        for day in months(month_end(start, 1), min(month_end(end, 12), END)):
            if (code, day) == KNOWN_GAP:
                continue
            value = str(100000 + (day.year - 1999) * 12 + day.month) if code == PAYROLL else "4.2"
            data.append({"year": str(day.year), "period": f"M{day.month:02}", "value": value})
        rows.append({"seriesID": code, "data": data})
    return {"status": "REQUEST_SUCCEEDED", "message": [], "Results": {"series": rows}}


def captures():
    return [(json.dumps(fixture(a, b)).encode(), STAMP) for a, b in WINDOWS]


class BLSHistoryTests(unittest.TestCase):
    def test_exact_plan_and_complete_normalization(self):
        plan = request_plan()
        self.assertEqual(len(plan), 3)
        self.assertTrue(all(int(p["endyear"]) - int(p["startyear"]) == 9 for p in plan))
        result = make_candidate(captures())
        self.assertEqual(len(result["observations"]), 968)
        self.assertEqual(len(result["documented_gaps"]), 1)
        self.assertFalse(result["point_in_time"])
        self.assertFalse(result["canonical_ingest_authorized"])
        self.assertEqual(result["observations"][1]["value"], "1")
        self.assertEqual(result["observations"][-1]["observation_date"], "2026-11-30")
        self.assertEqual(make_candidate(captures()), result)

    def test_reject_gap_conflict_invalid_rate_and_api_failure(self):
        for kind in ("gap", "conflict", "rate", "status", "duplicate"):
            rows = captures()
            data = fixture(*WINDOWS[1])
            series = data["Results"]["series"]
            if kind == "gap":
                series[0]["data"].pop()
            elif kind == "conflict":
                series[0]["data"][0]["value"] = "99999"
            elif kind == "rate":
                series[1]["data"][0]["value"] = "101"
            elif kind == "duplicate":
                series[0]["data"].append(series[0]["data"][0])
            else:
                data["status"] = "REQUEST_FAILED"
            rows[1] = (json.dumps(data).encode(), STAMP)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                make_candidate(rows)

    def test_reject_unqualified_capture_timestamp(self):
        rows = captures()
        rows[0] = (rows[0][0], "2000-01-01T00:00:00+00:00")
        with self.assertRaises(ValueError):
            make_candidate(rows)

    def test_explicit_source_gap_and_duplicate_gap(self):
        rows = captures()
        data = fixture(*WINDOWS[2])
        gap = {"year": "2025", "period": "M10", "value": "-"}
        data["Results"]["series"][1]["data"].append(gap)
        rows[2] = (json.dumps(data).encode(), STAMP)
        self.assertEqual(len(make_candidate(rows)["observations"]), 968)
        data["Results"]["series"][1]["data"].append(gap)
        rows[2] = (json.dumps(data).encode(), STAMP)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            make_candidate(rows)
