import json
import unittest
from unittest.mock import patch

from scripts.check_package_cd_protection import check_approval, check_verified_job
from scripts.resolve_package_release import resolve_ci_run, select_run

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

    def test_wait_for_pending_exact_main_ci(self):
        pending = dict(self.row, status="in_progress", conclusion=None)
        with (
            patch(
                "scripts.resolve_package_release.api",
                side_effect=[
                    json.dumps({"workflow_runs": []}),
                    json.dumps({"workflow_runs": [pending]}),
                    json.dumps({"workflow_runs": [self.row]}),
                ],
            ) as fetch,
            patch("scripts.resolve_package_release.time.sleep") as sleep,
        ):
            self.assertEqual(resolve_ci_run(REPO, SHA), "10")
            self.assertEqual(fetch.call_count, 3)
            self.assertEqual(sleep.call_count, 2)
            self.assertTrue(all("status=success" not in x.args[1] for x in fetch.call_args_list))

    def test_fail_without_wait_on_terminal_ci_failure(self):
        failed = dict(self.row, id=11, conclusion="failure")
        with (
            patch(
                "scripts.resolve_package_release.api",
                return_value=json.dumps({"workflow_runs": [self.row, failed]}),
            ),
            patch("scripts.resolve_package_release.time.sleep") as sleep,
        ):
            with self.assertRaisesRegex(ValueError, "Exact-main CI failed"):
                resolve_ci_run(REPO, SHA)
            sleep.assert_not_called()

    def test_wait_is_bounded_and_never_uses_old_main(self):
        old = dict(self.row, head_sha="c" * 40)
        with (
            patch(
                "scripts.resolve_package_release.api",
                return_value=json.dumps({"workflow_runs": [old]}),
            ),
            patch("scripts.resolve_package_release.CI_POLLS", 3),
            patch("scripts.resolve_package_release.time.sleep") as sleep,
        ):
            with self.assertRaisesRegex(ValueError, "wait exhausted"):
                resolve_ci_run(REPO, SHA)
            self.assertEqual(sleep.call_count, 2)
