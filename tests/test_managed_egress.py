import copy
import unittest

from scripts.check_managed_egress import REVIEWS, assess


class ManagedBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.catalog = {
            "client_roles_checked": 3,
            "client_login_count": 0,
            "client_privileged_role_count": 0,
            "client_writable_schema_count": 0,
            "sync_http_reachable_roles": 0,
            "login_roles": ["postgres", "authenticator"],
            "transport_schemas": ["net", "private_http"],
            "net_dependencies_present": True,
        }
        self.evidence = {
            "api_config": {
                "source": "MANAGEMENT_API",
                "exposed_schemas": ["public"],
                "evidence_ref": "synthetic-config",
            },
            "reviewed_login_roles": ["authenticator", "postgres"],
            "reviews": {
                key: {"status": "PASS", "evidence_ref": "synthetic-review"} for key in REVIEWS
            },
        }

    def test_complete_is_review_only(self):
        self.assertEqual(assess(self.catalog, self.evidence), ("READY_FOR_OWNER_REVIEW", []))

    def test_missing_api_config(self):
        self.evidence.pop("api_config")
        self.assertEqual(assess(self.catalog, self.evidence)[0], "UNVERIFIED")

    def test_exposed_transport(self):
        for schema in self.catalog["transport_schemas"]:
            with self.subTest(schema=schema):
                evidence = copy.deepcopy(self.evidence)
                evidence["api_config"]["exposed_schemas"].append(schema)
                self.assertEqual(assess(self.catalog, evidence)[0], "BLOCKED")

    def test_catalog_violations(self):
        for key in (
            "client_login_count",
            "client_privileged_role_count",
            "client_writable_schema_count",
            "sync_http_reachable_roles",
        ):
            with self.subTest(key=key):
                catalog = dict(self.catalog, **{key: 1})
                self.assertEqual(assess(catalog, self.evidence)[0], "BLOCKED")

    def test_login_drift(self):
        self.catalog["login_roles"].append("new_login")
        self.assertEqual(assess(self.catalog, self.evidence)[0], "BLOCKED")

    def test_missing_dependency(self):
        self.catalog["net_dependencies_present"] = False
        self.assertEqual(assess(self.catalog, self.evidence)[0], "UNVERIFIED")

    def test_review_fail_precedes_unknown(self):
        self.evidence.pop("api_config")
        self.evidence["reviews"][REVIEWS[0]]["status"] = "FAIL"
        self.assertEqual(assess(self.catalog, self.evidence)[0], "BLOCKED")

    def test_all_reviews_required(self):
        for key in REVIEWS:
            with self.subTest(key=key):
                evidence = copy.deepcopy(self.evidence)
                evidence["reviews"].pop(key)
                self.assertEqual(assess(self.catalog, evidence)[0], "UNVERIFIED")

    def test_untyped_evidence_rejected(self):
        self.catalog["client_login_count"] = False
        self.assertEqual(assess(self.catalog, self.evidence)[0], "UNVERIFIED")

    def test_owner_flag_not_a_waiver(self):
        self.evidence = {"owner_approved": True}
        self.assertEqual(assess(self.catalog, self.evidence)[0], "UNVERIFIED")
