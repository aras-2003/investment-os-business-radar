import copy
import unittest
from datetime import datetime, timedelta, timezone

from scripts.check_managed_egress import REVIEWS
from scripts.check_managed_egress_scope import (
    FAMILIES,
    NBP_DAILY_API_PREFIX,
    NBP_DAILY_FAMILY,
    NBP_DAILY_HTML,
    PROFILE,
    TREASURY_URL_PREFIX,
    assess_scope,
)


class ScopedManagedEgressTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 2, tzinfo=timezone.utc)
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
            "source_group": "NBP_FX",
            "target_ref": "synthetic-test",
            "commit_sha": "a" * 40,
            "reviewed_at": self.now.isoformat(),
            "requests": [
                {"method": method, "url": url} for method, url in sorted(FAMILIES["NBP_FX"])
            ],
            "api_config": {
                "source": "DASHBOARD",
                "exposed_schemas": ["public"],
                "evidence_ref": "synthetic-config",
            },
            "reviewed_login_roles": ["postgres", "authenticator"],
            "reviews": {
                key: {"status": "PASS", "evidence_ref": "synthetic-review"} for key in REVIEWS
            },
        }

    def check(self, family="NBP_FX", target_ref="synthetic-test", commit="a" * 40):
        return assess_scope(
            self.catalog,
            self.evidence,
            family=family,
            target_ref=target_ref,
            commit=commit,
            now=self.now,
        )[0]

    def test_exact_scope_is_review_only(self):
        self.assertEqual(self.check(), "READY_FOR_SCOPED_REVIEW")
        self.evidence["source_group"] = "BLS_EMP"
        self.evidence["requests"] = [
            {"method": method, "url": url} for method, url in sorted(FAMILIES["BLS_EMP"])
        ]
        self.assertEqual(self.check(family="BLS_EMP"), "READY_FOR_SCOPED_REVIEW")

    def test_wrong_scope_and_target(self):
        self.assertEqual(self.check(family="FED_H41"), "BLOCKED")
        self.assertEqual(self.check(family="BLS_EMP"), "BLOCKED")
        self.assertEqual(self.check(target_ref="other-target"), "BLOCKED")
        self.assertEqual(self.check(commit="b" * 40), "BLOCKED")

    def test_missing_and_expired_identity(self):
        self.evidence.pop("target_ref")
        self.assertEqual(self.check(), "UNVERIFIED")
        self.evidence["target_ref"] = "synthetic-test"
        for offset in (timedelta(days=-2), timedelta(seconds=1)):
            with self.subTest(offset=offset):
                self.evidence["reviewed_at"] = (self.now + offset).isoformat()
                self.assertEqual(self.check(), "BLOCKED")

    def test_request_allowlist(self):
        original = copy.deepcopy(self.evidence["requests"])
        self.evidence["requests"][0]["url"] = "https://example.invalid/"
        self.assertEqual(self.check(), "BLOCKED")
        self.evidence["requests"] = original[:1]
        self.assertEqual(self.check(), "BLOCKED")
        self.evidence.pop("requests")
        self.assertEqual(self.check(), "UNVERIFIED")

    def test_private_schema_exposure(self):
        for schema in ("net", "radar_runtime", "investment_os_internal"):
            with self.subTest(schema=schema):
                self.evidence["api_config"]["exposed_schemas"] = ["public", schema]
                self.assertEqual(self.check(), "BLOCKED")

    def test_existing_controls_still_mandatory(self):
        self.evidence.pop("api_config")
        self.assertEqual(self.check(), "UNVERIFIED")
        self.catalog["client_login_count"] = 1
        self.assertEqual(self.check(), "BLOCKED")

    def test_missing_transport_not_qualified(self):
        self.catalog["net_dependencies_present"] = False
        self.assertEqual(self.check(), "UNVERIFIED")

    def treasury(self, month="202601"):
        self.evidence["source_group"] = "US_TREASURY"
        self.evidence["requests"] = [{"method": "GET", "url": TREASURY_URL_PREFIX + month}]

    def test_treasury_exact_month(self):
        for month in ("199001", "202512", "202601"):
            with self.subTest(month=month):
                self.treasury(month)
                self.assertEqual(self.check(family="US_TREASURY"), "READY_FOR_SCOPED_REVIEW")

    def test_treasury_invalid_month(self):
        for month in ("198912", "202600", "202613", "202602", "20261", "202601&x=1"):
            with self.subTest(month=month):
                self.treasury(month)
                self.assertEqual(self.check(family="US_TREASURY"), "BLOCKED")

    def test_treasury_scope_cannot_expand(self):
        self.treasury()
        original = copy.deepcopy(self.evidence["requests"])
        for url in (
            original[0]["url"].replace("https:", "http:"),
            original[0]["url"].replace("home.treasury.gov", "home.treasury.gov.example.invalid"),
            original[0]["url"].replace(
                "daily_treasury_yield_curve", "daily_treasury_real_yield_curve"
            ),
            original[0]["url"].replace("field_tdr_date_value_month", "field_tdr_date_value"),
            original[0]["url"] + "#fragment",
        ):
            with self.subTest(url=url):
                self.evidence["requests"] = [{"method": "GET", "url": url}]
                self.assertEqual(self.check(family="US_TREASURY"), "BLOCKED")
        self.evidence["requests"] = [{"method": "POST", "url": original[0]["url"]}]
        self.assertEqual(self.check(family="US_TREASURY"), "BLOCKED")
        self.evidence["requests"] = original + [
            {"method": "GET", "url": TREASURY_URL_PREFIX + "202512"}
        ]
        self.assertEqual(self.check(family="US_TREASURY"), "BLOCKED")

    def test_treasury_requires_same_security_evidence(self):
        self.treasury()
        self.assertEqual(self.check(), "BLOCKED")
        self.assertEqual(self.check(family="US_TREASURY", commit="b" * 40), "BLOCKED")
        self.evidence["api_config"]["exposed_schemas"].append("net")
        self.assertEqual(self.check(family="US_TREASURY"), "BLOCKED")
        self.evidence.pop("api_config")
        self.assertEqual(self.check(family="US_TREASURY"), "UNVERIFIED")

    def test_treasury_static_exact_scope(self):
        family = "US_TREASURY_STATIC"
        self.evidence["source_group"] = family
        method, url = next(iter(FAMILIES[family]))
        self.evidence["requests"] = [{"method": method, "url": url}]
        self.assertEqual(self.check(family=family), "READY_FOR_SCOPED_REVIEW")
        self.assertEqual(self.check(family="US_TREASURY"), "BLOCKED")
        self.assertEqual(self.check(family=family, commit="b" * 40), "BLOCKED")
        for bad_url in (
            url.replace("yield.xml", "real_yield.xml"),
            url + "?x=1",
            url + "#fragment",
            url.replace("https:", "http:"),
            TREASURY_URL_PREFIX + "202601",
        ):
            with self.subTest(url=bad_url):
                self.evidence["requests"] = [{"method": method, "url": bad_url}]
                self.assertEqual(self.check(family=family), "BLOCKED")
        self.evidence["requests"] = [{"method": "POST", "url": url}]
        self.assertEqual(self.check(family=family), "BLOCKED")
        self.evidence["requests"] = [{"method": method, "url": url}]
        self.evidence["api_config"]["exposed_schemas"].append("net")
        self.assertEqual(self.check(family=family), "BLOCKED")

    def nbp_daily(self, day="2026-01-02", end=None):
        self.evidence["source_group"] = NBP_DAILY_FAMILY
        self.evidence["requests"] = [
            {"method": "GET", "url": NBP_DAILY_HTML},
            {
                "method": "GET",
                "url": NBP_DAILY_API_PREFIX + day + "/" + (end or day) + "/?format=json",
            },
        ]

    def test_nbp_daily_exact_pair(self):
        for day in ("2025-12-26", "2026-01-02"):
            with self.subTest(day=day):
                self.nbp_daily(day)
                self.assertEqual(self.check(family=NBP_DAILY_FAMILY), "READY_FOR_SCOPED_REVIEW")
        self.assertEqual(self.check(), "BLOCKED")

    def test_nbp_daily_invalid_dates_and_range(self):
        for day, end in (
            ("2025-12-25", None),
            ("2026-01-03", None),
            ("2026-01-05", None),
            ("2026-02-30", None),
            ("2026-01-01", "2026-01-02"),
        ):
            with self.subTest(day=day, end=end):
                self.nbp_daily(day, end)
                self.assertEqual(self.check(family=NBP_DAILY_FAMILY), "BLOCKED")

    def test_nbp_daily_cannot_expand(self):
        self.nbp_daily()
        original = copy.deepcopy(self.evidence["requests"])
        for url in (
            original[1]["url"] + "&x=1",
            original[1]["url"] + "#fragment",
            original[1]["url"].replace("https:", "http:"),
            original[1]["url"].replace("api.nbp.pl", "api.nbp.pl.example.invalid"),
        ):
            with self.subTest(url=url):
                self.evidence["requests"] = [original[0], {"method": "GET", "url": url}]
                self.assertEqual(self.check(family=NBP_DAILY_FAMILY), "BLOCKED")
        self.evidence["requests"] = [original[0], dict(original[1], method="POST")]
        self.assertEqual(self.check(family=NBP_DAILY_FAMILY), "BLOCKED")
        self.evidence["requests"] = original[:1]
        self.assertEqual(self.check(family=NBP_DAILY_FAMILY), "BLOCKED")
        self.evidence["requests"] = original
        self.evidence["api_config"]["exposed_schemas"].append("net")
        self.assertEqual(self.check(family=NBP_DAILY_FAMILY), "BLOCKED")
