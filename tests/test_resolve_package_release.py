import unittest

from scripts.check_package_cd_protection import check_approval, check_verified_job
from scripts.resolve_package_release import select_run

SHA = "a" * 40
DIGEST = "b" * 64
REPO = "owner/repo"


class ResolveReleaseTests(unittest.TestCase):
    def setUp(self):
        self.row = {
            "id": 10,
            "head_sha": SHA,
            "head_branch": "main",
            "event": "push",
            "status": "completed",
            "conclusion": "success",
            "path": ".github/workflows/architecture-ci.yml",
            "repository": {"full_name": REPO},
            "head_repository": {"full_name": REPO},
        }

    def test_select_latest_successful_exact_main(self):
        self.assertEqual(select_run([self.row, dict(self.row, id=11)], REPO, SHA), "11")

    def test_no_pr_or_old_main(self):
        for row in (dict(self.row, event="pull_request"), dict(self.row, head_sha="c" * 40)):
            with self.assertRaises(ValueError):
                select_run([row], REPO, SHA)

    def test_no_comment_for_same_run_nbp(self):
        review = {
            "state": "approved",
            "user": {"login": "owner"},
            "environments": [{"name": "production"}],
            "comment": "",
        }
        check_approval([review], "owner", SHA, DIGEST, bound_run=True)
        with self.assertRaises(ValueError):
            check_approval([review], "owner", SHA, DIGEST)
        check_approval([review], "owner", SHA, DIGEST, "BLS", SHA, bound_run=True)
        with self.assertRaises(ValueError):
            check_approval([review], "owner", SHA, DIGEST, "BLS", SHA)

    def test_verified_job_identity(self):
        run = dict(
            self.row,
            event="workflow_dispatch",
            path=".github/workflows/package-production.yml",
            run_attempt=1,
            actor={"login": "owner"},
        )
        job = dict(self.row, name="verify", run_id=10, run_attempt=1)
        check_verified_job(run, {"jobs": [job]}, REPO, SHA, "10")
        for changed in (dict(job, conclusion="failure"), dict(job, run_id=11)):
            with self.assertRaises(ValueError):
                check_verified_job(run, {"jobs": [changed]}, REPO, SHA, "10")
