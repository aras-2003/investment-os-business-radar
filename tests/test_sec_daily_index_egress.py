"""Synthetic evidence only: no SEC network access or private target data."""

import copy
import unittest
from datetime import datetime, timedelta, timezone

from scripts.check_managed_egress import REVIEWS
from scripts.check_managed_egress_scope import (
    PROFILE,
    SEC_INDEX_ENTITY_BYTES,
    SEC_INDEX_FAMILY,
    SEC_INDEX_RETENTION_BYTES,
    SEC_INDEX_REVIEWS,
    SEC_INDEX_URL_PREFIX,
    assess_scope,
)


class SecDailyIndexEgressTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 5, 9, tzinfo=timezone.utc)
        self.day = "2026-01-02"
        self.url = SEC_INDEX_URL_PREFIX + "2026/QTR1/master.20260102.idx"
        self.catalog = {
            "client_roles_checked": 3,
            "client_login_count": 0,
            "client_privileged_role_count": 0,
            "client_writable_schema_count": 0,
            "sync_http_reachable_roles": 0,
            "login_roles": ["postgres", "authenticator"],
            "transport_schemas": ["net"],
            "net_dependencies_present": True,
        }
        self.evidence = {
            "profile": PROFILE,
            "source_group": SEC_INDEX_FAMILY,
            "target_ref": "synthetic-test",
            "commit_sha": "a" * 40,
            "reviewed_at": self.now.isoformat(),
            "requests": [{"method": "GET", "url": self.url}],
            "retention_byte_cap": SEC_INDEX_RETENTION_BYTES,
            "entity_byte_cap": SEC_INDEX_ENTITY_BYTES,
            "api_config": {
                "source": "DASHBOARD",
                "exposed_schemas": ["public"],
                "evidence_ref": "synthetic-config",
            },
            "reviewed_login_roles": ["postgres", "authenticator"],
            "reviews": {
                key: {"status": "PASS", "evidence_ref": "synthetic-review"}
                for key in (*REVIEWS, *SEC_INDEX_REVIEWS)
            },
        }

    def check(self, **overrides):
        args = {
            "family": SEC_INDEX_FAMILY,
            "target_ref": "synthetic-test",
            "commit": "a" * 40,
            "now": self.now,
            "expected_index_date": self.day,
        }
        args.update(overrides)
        return assess_scope(self.catalog, self.evidence, **args)[0]

    def test_exact_review_only(self):
        self.assertEqual(self.check(), "READY_FOR_SCOPED_REVIEW")
        self.assertEqual(self.check(expected_index_date=None), "BLOCKED")
        self.assertEqual(self.check(expected_ciks=["0000000001"]), "BLOCKED")
        self.assertEqual(self.check(family="NBP_FX"), "BLOCKED")
        self.assertEqual(self.check(commit="b" * 40), "BLOCKED")

    def test_wrong_due_date_and_time(self):
        for day in (
            "2025-12-26",
            "2026-01-03",
            "2026-01-05",
            "2026-01-06",
            "2026-02-30",
            "20260102",
            20260102,
            "2025-12-31",
        ):
            with self.subTest(day=day):
                self.assertEqual(self.check(expected_index_date=day), "BLOCKED")
        self.assertEqual(self.check(now=self.now - timedelta(seconds=1)), "BLOCKED")
        self.evidence["reviewed_at"] = (self.now - timedelta(hours=1)).isoformat()
        self.assertEqual(self.check(now=self.now - timedelta(seconds=1)), "BLOCKED")

    def test_year_quarter_boundary(self):
        self.evidence["requests"][0]["url"] = (
            SEC_INDEX_URL_PREFIX + "2025/QTR4/master.20251231.idx"
        )
        self.assertEqual(
            self.check(expected_index_date="2025-12-31"), "READY_FOR_SCOPED_REVIEW"
        )
        self.evidence["requests"][0]["url"] = self.url.replace("QTR1", "QTR4")
        self.assertEqual(self.check(), "BLOCKED")

    def test_exact_url_and_method(self):
        for url in (
            self.url + "?x=1",
            self.url + "#fragment",
            self.url.replace("https:", "http:"),
            self.url.replace("www.sec.gov", "www.sec.gov:443"),
            self.url.replace("www.sec.gov", "www.sec.gov.example.invalid"),
            self.url.replace("/2026/", "/2025/"),
            self.url.replace("QTR1", "QTR2"),
            self.url.replace("master.", "form."),
            self.url.replace(".idx", ".idx.gz"),
            self.url.replace("20260102", "20260101"),
            "https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json",
        ):
            with self.subTest(url=url):
                self.evidence["requests"] = [{"method": "GET", "url": url}]
                self.assertEqual(self.check(), "BLOCKED")
        self.evidence["requests"] = [{"method": "POST", "url": self.url}]
        self.assertEqual(self.check(), "BLOCKED")
        self.evidence["requests"] = [
            {"method": "GET", "url": self.url},
            {"method": "GET", "url": self.url.replace("20260102", "20260101")},
        ]
        self.assertEqual(self.check(), "BLOCKED")

    def test_cap_validation(self):
        original = copy.deepcopy(self.evidence)
        for key, limit in (
            ("retention_byte_cap", SEC_INDEX_RETENTION_BYTES),
            ("entity_byte_cap", SEC_INDEX_ENTITY_BYTES),
        ):
            for value in (0, -1, True, str(limit), limit + 1):
                with self.subTest(key=key, value=value):
                    self.evidence = dict(original, **{key: value})
                    self.assertEqual(self.check(), "BLOCKED")
            self.evidence = dict(original)
            self.evidence.pop(key)
            self.assertEqual(self.check(), "UNVERIFIED")
        self.evidence = dict(original, retention_byte_cap=1)
        self.assertEqual(self.check(), "BLOCKED")

    def test_reviews_and_controls(self):
        for key in SEC_INDEX_REVIEWS:
            with self.subTest(key=key):
                original = self.evidence["reviews"].pop(key)
                self.assertEqual(self.check(), "UNVERIFIED")
                self.evidence["reviews"][key] = dict(original, evidence_ref="")
                self.assertEqual(self.check(), "UNVERIFIED")
                self.evidence["reviews"][key] = dict(original, status="FAIL")
                self.assertEqual(self.check(), "BLOCKED")
                self.evidence["reviews"][key] = original
        self.evidence["reviewed_at"] = (self.now - timedelta(hours=25)).isoformat()
        self.assertEqual(self.check(), "BLOCKED")
        self.evidence["reviewed_at"] = self.now.isoformat()
        self.evidence["api_config"]["exposed_schemas"].append("net")
        self.assertEqual(self.check(), "BLOCKED")
        self.evidence["api_config"]["exposed_schemas"].remove("net")
        self.catalog["sync_http_reachable_roles"] = 1
        self.assertEqual(self.check(), "BLOCKED")
