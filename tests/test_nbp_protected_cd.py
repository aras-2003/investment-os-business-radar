import copy
import unittest
from datetime import datetime, timezone

from scripts.check_package_cd_protection import check_approval, check_environment, check_rules
from scripts.deploy_nbp_cutover import (
    DEPENDENCIES,
    REVIEW_ITEMS,
    dependency_guard,
    validate_evidence,
)

COMMIT = "a" * 40
DIGEST = "b" * 64
OWNER = "synthetic-owner"


class ProtectedCdTests(unittest.TestCase):
    def setUp(self):
        self.env = {
            "deployment_branch_policy": {
                "protected_branches": False,
                "custom_branch_policies": True,
            },
            "protection_rules": [
                {
                    "type": "required_reviewers",
                    "reviewers": [{"type": "User", "reviewer": {"login": OWNER}}],
                }
            ],
        }
        self.branches = {"total_count": 1, "branch_policies": [{"name": "main", "type": "branch"}]}
        self.rules = [
            {"type": kind} for kind in ("pull_request", "non_fast_forward", "deletion")
        ] + [
            {
                "type": "required_status_checks",
                "parameters": {"required_status_checks": [{"context": "quality-summary"}]},
            }
        ]
        self.rulesets = [{"id": 1, "enforcement": "active", "updated_at": "t", "bypass_actors": []}]
        self.reviews = [
            {
                "state": "approved",
                "user": {"login": OWNER},
                "environments": [{"name": "production"}],
                "comment": f"NBP {COMMIT} {DIGEST}",
            }
        ]

    def test_exact_environment(self):
        check_environment(self.env, self.branches, OWNER)
        self.branches["branch_policies"][0]["name"] = "*"
        with self.assertRaises(ValueError):
            check_environment(self.env, self.branches, OWNER)

    def test_owner_only(self):
        self.env["protection_rules"][0]["reviewers"][0]["reviewer"]["login"] = "other"
        with self.assertRaises(ValueError):
            check_environment(self.env, self.branches, OWNER)

    def test_required_rules_and_no_bypass(self):
        check_rules(self.rules, self.rulesets)
        self.rulesets[0]["bypass_actors"] = [{"actor_type": "Integration"}]
        with self.assertRaises(ValueError):
            check_rules(self.rules, self.rulesets)
        self.rulesets[0]["bypass_actors"] = []
        self.rules.pop(0)
        with self.assertRaises(ValueError):
            check_rules(self.rules, self.rulesets)

    def test_hidden_bypass_requires_fresh_private_snapshot_for_deploy(self):
        self.rulesets[0].pop("bypass_actors")
        check_rules(self.rules, self.rulesets)
        with self.assertRaises(ValueError):
            check_rules(self.rules, self.rulesets, {})
        reviewed = {"1": {"updated_at": "t", "bypass_actors": [], "evidence_ref": "synthetic"}}
        check_rules(self.rules, self.rulesets, reviewed)
        self.rulesets[0]["updated_at"] = "changed"
        with self.assertRaises(ValueError):
            check_rules(self.rules, self.rulesets, reviewed)

    def test_approval_is_bound_to_commit_and_digest(self):
        check_approval(self.reviews, OWNER, COMMIT, DIGEST)
        for owner, commit, digest in (
            ("other", COMMIT, DIGEST),
            (OWNER, "c" * 40, DIGEST),
            (OWNER, COMMIT, "d" * 64),
        ):
            with self.assertRaises(ValueError):
                check_approval(self.reviews, owner, commit, digest)
        self.reviews[0]["state"] = "rejected"
        with self.assertRaises(ValueError):
            check_approval(self.reviews, OWNER, COMMIT, DIGEST)


class PrivateEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 2, tzinfo=timezone.utc)
        self.evidence = {
            "scope": "NBP_PRODUCTION_RELEASE_V1",
            "commit": COMMIT,
            "candidate_sha256": DIGEST,
            "project_ref": "a" * 20,
            "legacy_md5": "b" * 32,
            "reviewed_at": self.now.isoformat(),
            "dependencies": dict.fromkeys(DEPENDENCIES, "c" * 32),
            "reviews": dict.fromkeys(REVIEW_ITEMS, "synthetic-reviewed-evidence"),
        }

    def check(self, evidence):
        return validate_evidence(evidence, COMMIT, DIGEST, self.now)

    def test_reviewed_exact_evidence(self):
        self.check(self.evidence)
        self.assertIn("NBP_DEPENDENCY_DRIFT", dependency_guard(self.evidence))

    def test_stale_wrong_target_and_missing_evidence(self):
        for key, value in (
            ("reviewed_at", "2026-01-01T00:00:00+01:00"),
            ("project_ref", "wrong"),
            ("candidate_sha256", "d" * 64),
            ("reviews", {}),
            ("dependencies", {}),
        ):
            with self.subTest(key=key):
                altered = copy.deepcopy(self.evidence)
                altered[key] = value
                with self.assertRaises(ValueError):
                    self.check(altered)

    def test_injected_dependency_value_rejected(self):
        self.evidence["dependencies"][DEPENDENCIES[0]] = "invalid'; SELECT 1;"
        with self.assertRaises(ValueError):
            self.check(self.evidence)
