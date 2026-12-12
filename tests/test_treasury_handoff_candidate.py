"""Offline DB-API handoff candidate; not an admitted worker or a deployment."""

import hashlib
import unittest
from contextlib import contextmanager
from datetime import datetime, timezone

URL = "https://home.treasury.gov/sites/default/files/interest-rates/yield.xml"
SERIES = (
    ("UST_3M", "BC_3MONTH"),
    ("UST_2Y", "BC_2YEAR"),
    ("UST_10Y", "BC_10YEAR"),
    ("UST_30Y", "BC_30YEAR"),
)
RESOLVE = """
SELECT source_contract_id, metric_code, series_code
FROM public.dr_source_contracts
WHERE provider = 'US Treasury'
    AND access_method = 'TREASURY_STATIC_XML_GET'
    AND storage_status = 'APPROVED'
    AND source_url = %s
    AND approved_at <= %s
    AND (valid_until IS NULL OR valid_until >= %s)
    AND (metric_code, series_code) IN (
        ('UST_3M', 'BC_3MONTH'), ('UST_2Y', 'BC_2YEAR'),
        ('UST_10Y', 'BC_10YEAR'), ('UST_30Y', 'BC_30YEAR')
    )
ORDER BY source_contract_id
FOR UPDATE
"""
WRITE = "SELECT public.dr_ingest_treasury_static_v01(%s, %s, %s, %s)"


def handoff(conn, run_id, payload, retrieved_at, *, http_status, request_url):
    """Reuse the legacy writer atomically; return Bronze capture evidence only."""
    if (
        http_status != 200
        or request_url != URL
        or not run_id
        or not isinstance(payload, str)
        or not payload
        or len(payload.encode("utf-8")) > 1_000_000
        or retrieved_at.tzinfo is None
    ):
        raise ValueError("Invalid response identity")
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    results = []
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(RESOLVE, (URL, retrieved_at, retrieved_at))
        contracts = cur.fetchall()
        identities = {(metric, series) for _, metric, series in contracts}
        if len(contracts) != 4 or identities != set(SERIES):
            raise ValueError("Incomplete or ambiguous approved static scope")
        for source_id, metric, _ in contracts:
            cur.execute(WRITE, (run_id, source_id, payload, retrieved_at))
            result = cur.fetchone()[0]
            count = result["readback_count"]
            if (
                result["metric_code"] != metric
                or result["sha256"] != digest
                or result["verified_pit"] != 0
                or count <= 0
                or result["unknown_publication"] != count
                or result["inserted"] + result["reused"] != count
            ):
                raise ValueError("Legacy writer evidence mismatch")
            results.append((metric, count))
    return {"status": "CAPTURED_UNVERIFIED", "sha256": digest, "series": sorted(results)}


class SyntheticConnection:
    """Disposable fake of transaction and existing writer; no network or database."""

    def __init__(self):
        self.contracts = [(i, *pair) for i, pair in enumerate(SERIES, start=1)]
        self.rows = set()
        self.pending = set()
        self.fail_id = None
        self.last = None

    @contextmanager
    def transaction(self):
        try:
            yield
        except Exception:
            self.pending.clear()
            raise
        else:
            self.rows.update(self.pending)
            self.pending.clear()

    @contextmanager
    def cursor(self):
        yield self

    def execute(self, query, params):
        if query == RESOLVE:
            self.last = self.contracts
            return
        if query != WRITE:
            raise AssertionError("Unexpected SQL")
        _, source_id, body, _ = params
        if source_id == self.fail_id:
            raise ValueError("Synthetic writer failure")
        digest = hashlib.sha256(body.encode()).hexdigest()
        row = (source_id, digest)
        inserted = int(row not in self.rows and row not in self.pending)
        self.pending.add(row)
        metric = next(metric for ident, metric, _ in self.contracts if ident == source_id)
        self.last = (
            {
                "metric_code": metric,
                "sha256": digest,
                "readback_count": 1,
                "verified_pit": 0,
                "unknown_publication": 1,
                "inserted": inserted,
                "reused": 1 - inserted,
            },
        )

    def fetchall(self):
        return self.last

    def fetchone(self):
        return self.last


class TreasuryHandoffTests(unittest.TestCase):
    def setUp(self):
        self.conn = SyntheticConnection()
        self.now = datetime(2026, 1, 2, tzinfo=timezone.utc)

    def invoke(self, **overrides):
        args = {"http_status": 200, "request_url": URL} | overrides
        return handoff(self.conn, "synthetic-run", "<synthetic/>", self.now, **args)

    def test_four_series_and_replay(self):
        first = self.invoke()
        self.assertEqual(first["status"], "CAPTURED_UNVERIFIED")
        self.assertEqual(len(first["series"]), 4)
        self.assertEqual(first, self.invoke())
        self.assertEqual(len(self.conn.rows), 4)

    def test_failure_rolls_back_all_series(self):
        self.conn.fail_id = 4
        with self.assertRaises(ValueError):
            self.invoke()
        self.assertEqual(self.conn.rows, set())
        self.assertEqual(self.conn.pending, set())

    def test_missing_and_duplicate_source_contracts(self):
        original = self.conn.contracts
        for scope in (original[:3], original + [original[0]]):
            self.conn.contracts = scope
            with self.assertRaises(ValueError):
                self.invoke()
        self.assertEqual(self.conn.rows, set())

    def test_wrong_response_does_not_call_writer(self):
        for args in ({"http_status": 503}, {"request_url": URL + "?extra=1"}):
            with self.assertRaises(ValueError):
                self.invoke(**args)
        self.assertEqual(self.conn.rows, set())
