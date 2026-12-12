import json
import subprocess
import unittest
from unittest.mock import patch

from scripts.bls_release_identity import (
    JOBS,
    parse_identity,
    preflight_api,
    resolve_preflight,
    verify_preflight,
)
from scripts.resolve_package_release import resolve

REPO = "owner/repo"
SHA = "a" * 40
PRIVATE = "b" * 40
DIGEST = "c" * 64
RUN = "10"
STAMP = "2026-12-12T14:58:32.2046247Z "


def log():
    return "\n".join(
        STAMP + line
        for line in (
            "PASS: BLS private token and exact rehearsed SQL",
            f"Public main: {SHA}",
            f"Private main: {PRIVATE}",
            f"Candidate ZIP SHA256: {DIGEST}",
        )
    ).encode()


def run():
    return {
        "id": int(RUN),
        "head_sha": SHA,
        "head_branch": "main",
        "event": "workflow_dispatch",
        "path": ".github/workflows/package-production.yml",
        "display_title": "BLS preflight",
        "repository": {"full_name": REPO},
        "head_repository": {"full_name": REPO},
        "actor": {"login": "owner"},
        "run_attempt": 1,
        "status": "completed",
        "conclusion": "success",
    }


def jobs():
    return {
        "total_count": len(JOBS),
        "jobs": [
            {
                "id": 20 + i,
                "name": name,
                "head_sha": SHA,
                "run_id": int(RUN),
                "run_attempt": 1,
                "status": "completed",
                "conclusion": result,
            }
            for i, (name, result) in enumerate(JOBS.items())
        ],
    }


class BLSReleaseIdentityTests(unittest.TestCase):
    def fetch(self, repo, path):
        self.assertEqual(repo, REPO)
        if path.startswith("actions/workflows/"):
            return json.dumps({"workflow_runs": [run()]})
        if path == f"actions/runs/{RUN}":
            return json.dumps(run())
        if path == f"actions/runs/{RUN}/attempts/1/jobs?per_page=100":
            return json.dumps(jobs())
        if path == "actions/jobs/20/logs":
            return log()
        raise AssertionError(path)

    def test_exact_preflight_resolution(self):
        self.assertEqual(resolve_preflight(REPO, SHA, self.fetch), (PRIVATE, DIGEST, RUN))
        self.assertEqual(verify_preflight(REPO, SHA, RUN, self.fetch), (PRIVATE, DIGEST))

    def test_fail_closed_log_identity(self):
        for raw in (
            log().replace(SHA.encode(), PRIVATE.encode()),
            log() + b"\n" + log(),
            log().replace(b"PASS: BLS", b"FAIL: BLS"),
            log().replace(DIGEST.encode(), b"fake"),
        ):
            with self.assertRaises(ValueError):
                parse_identity(raw, SHA)

    def test_fail_closed_wrong_run_or_job(self):
        for changed in (
            {"head_sha": PRIVATE},
            {"actor": {"login": "someone"}},
            {"run_attempt": 2},
            {"display_title": "BLS deploy"},
        ):

            def fetch(repo, path):
                if path == f"actions/runs/{RUN}":
                    return json.dumps(run() | changed)
                return self.fetch(repo, path)

            with self.assertRaises(ValueError):
                verify_preflight(REPO, SHA, RUN, fetch)

        def failed_job(repo, path):
            if path.endswith("/jobs?per_page=100"):
                rows = jobs()
                rows["jobs"][0]["conclusion"] = "failure"
                return json.dumps(rows)
            return self.fetch(repo, path)

        with self.assertRaises(ValueError):
            verify_preflight(REPO, SHA, RUN, failed_job)

    def test_resolver_needs_no_operator_hash(self):
        with (
            patch("scripts.resolve_package_release.resolve_ci_run", return_value="1"),
            patch(
                "scripts.resolve_package_release.resolve_preflight",
                return_value=(PRIVATE, DIGEST, RUN),
            ),
            patch("scripts.resolve_package_release.make_candidate", return_value=b"nbp"),
        ):
            self.assertEqual(resolve(REPO, SHA, "BLS"), ("1", PRIVATE, DIGEST, RUN))
            ci, private, digest, preflight = resolve(REPO, SHA, "NBP")
            self.assertEqual((ci, private, preflight), ("1", "", ""))
            self.assertEqual(len(digest), 64)

    def test_raw_log_capture_handles_hosted_runner_ansi(self):
        raw = (STAMP + "\x1b[36;1mcheckout\x1b[0m\n").encode() + log()
        with (
            patch("scripts.bls_release_identity.subprocess.check_output", return_value=raw) as cmd,
            patch("builtins.print") as output,
        ):
            self.assertEqual(
                parse_identity(preflight_api(REPO, "actions/jobs/20/logs"), SHA),
                (PRIVATE, DIGEST),
            )
            cmd.assert_called_once_with(
                ["gh", "api", "--allow-escape-sequences", f"repos/{REPO}/actions/jobs/20/logs"],
                stderr=subprocess.DEVNULL,
                timeout=30,
            )
            output.assert_not_called()

    def test_ansi_exception_is_limited_to_job_log_endpoint(self):
        with (
            patch("scripts.bls_release_identity.api", return_value=b"metadata") as api,
            patch("scripts.bls_release_identity.subprocess.check_output") as cmd,
        ):
            self.assertEqual(preflight_api(REPO, "actions/runs/10"), b"metadata")
            api.assert_called_once_with(REPO, "actions/runs/10")
            cmd.assert_not_called()
            with self.assertRaises(ValueError):
                preflight_api("../bad", "actions/jobs/20/logs")

    def test_default_resolver_and_verifier_use_raw_log_transport(self):
        raw = (STAMP + "\x1b[36;1mcheckout\x1b[0m\n").encode() + log()
        with (
            patch("scripts.bls_release_identity.api", side_effect=self.fetch),
            patch("scripts.bls_release_identity.subprocess.check_output", return_value=raw) as cmd,
        ):
            self.assertEqual(resolve_preflight(REPO, SHA), (PRIVATE, DIGEST, RUN))
            self.assertEqual(verify_preflight(REPO, SHA, RUN), (PRIVATE, DIGEST))
            self.assertEqual(cmd.call_count, 2)
            for call in cmd.call_args_list:
                self.assertIn("--allow-escape-sequences", call.args[0])
