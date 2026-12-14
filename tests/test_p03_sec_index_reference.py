"""Offline P03 reference oracle; not an admitted runtime adapter."""

import re
import unittest
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

FORMS = frozenset(("10-K", "10-Q", "6-K", "8-K", "10-K/A", "10-Q/A", "6-K/A", "8-K/A"))
CIK = re.compile(r"[0-9]{1,10}")
ACCESSION = re.compile(r"(?:[0-9]{18}|[0-9]{10}-[0-9]{2}-[0-9]{6})")
EASTERN = ZoneInfo("America/New_York")


def normalize_identity(cik, accession):
    if not CIK.fullmatch(cik) or int(cik) == 0:
        raise ValueError("invalid CIK")
    if not ACCESSION.fullmatch(accession):
        raise ValueError("invalid accession")
    return cik.zfill(10), accession.replace("-", "")


def reference_manifest(rows, approved_ciks, cutoff):
    """Project approved filing identities from already parsed, dated evidence.

    Input tuples: CIK, accession, form, filing date, index date, observed time.
    No publication timestamp inferred from an index date. No queue writes.
    """
    if cutoff.utcoffset() is None:
        raise ValueError("cutoff requires timezone")
    approved = {normalize_identity(cik, "0000000000-00-000000")[0] for cik in approved_ciks}
    records = {}
    for cik, accession, form, filed, indexed, observed in rows:
        if observed.utcoffset() is None:
            raise ValueError("observation requires timezone")
        if observed > cutoff or form not in FORMS:
            continue
        key = normalize_identity(cik, accession)
        if key[0] not in approved:
            continue
        observed = observed.astimezone(UTC)
        if filed > indexed or indexed > observed.astimezone(EASTERN).date():
            raise ValueError("impossible date ordering")
        previous = records.get(key)
        if previous is not None and previous[:2] != (form, filed):
            raise ValueError("conflicting filing identity")
        evidence = (indexed, observed)
        if previous is None or (observed, indexed) < (previous[3], previous[2]):
            records[key] = (form, filed, *evidence)
    return tuple((key, records[key]) for key in sorted(records))


class SecIndexReferenceTest(unittest.TestCase):
    def setUp(self):
        self.filed = date(2026, 1, 2)
        self.indexed = date(2026, 1, 3)
        self.observed = datetime(2026, 1, 4, tzinfo=UTC)
        self.cutoff = datetime(2026, 1, 5, tzinfo=UTC)
        self.accession = "0000000001-26-000001"
        self.row = ("1", self.accession, "10-K", self.filed, self.indexed, self.observed)

    def test_exact_replay_and_order(self):
        second = ("2", *self.row[1:])
        expected = reference_manifest([self.row, second], ["1", "2"], self.cutoff)
        self.assertEqual(len(expected), 2)
        replay = reference_manifest([second, self.row, self.row], ["1", "2"], self.cutoff)
        self.assertEqual(expected, replay)

    def test_compact_accession_parity(self):
        compact = (self.row[0], self.accession.replace("-", ""), *self.row[2:])
        expected = reference_manifest([self.row], ["1"], self.cutoff)
        self.assertEqual(expected, reference_manifest([compact, self.row], ["1"], self.cutoff))

    def test_pit_and_scope(self):
        future = ("2", *self.row[1:-1], datetime(2026, 1, 6, tzinfo=UTC))
        other = ("3", *self.row[1:])
        result = reference_manifest([future, other, self.row], ["1", "2"], self.cutoff)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0][0], ("0000000001", self.accession.replace("-", "")))

    def test_late_filing_and_amendment(self):
        amendment = ("1", "0000000001-26-000002", "10-K/A", *self.row[3:])
        result = reference_manifest([amendment, self.row], ["1"], self.cutoff)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0][1][1:3], (self.filed, self.indexed))

    def test_conflict_fails_closed(self):
        conflict = (*self.row[:2], "8-K", *self.row[3:])
        with self.assertRaisesRegex(ValueError, "conflicting"):
            reference_manifest([self.row, conflict], ["1"], self.cutoff)

    def test_invalid_identity(self):
        with self.assertRaisesRegex(ValueError, "invalid CIK"):
            normalize_identity("0", self.accession)
        with self.assertRaisesRegex(ValueError, "invalid accession"):
            normalize_identity("1", "../invalid")

    def test_no_invented_availability(self):
        earlier = ("1", *self.row[1:-1], datetime(2026, 1, 3, 12, tzinfo=UTC))
        result = reference_manifest([self.row, earlier], ["1"], self.cutoff)
        self.assertEqual(result[0][1][3], earlier[-1])

    def test_unsupported_form(self):
        other = (*self.row[:2], "425", *self.row[3:])
        self.assertEqual(reference_manifest([other], ["1"], self.cutoff), ())

    def test_invalid_time(self):
        with self.assertRaisesRegex(ValueError, "timezone"):
            reference_manifest([self.row], ["1"], datetime(2026, 1, 5))
        future_filed = (*self.row[:3], date(2026, 1, 4), *self.row[4:])
        with self.assertRaisesRegex(ValueError, "date ordering"):
            reference_manifest([future_filed], ["1"], self.cutoff)
