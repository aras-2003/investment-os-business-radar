import unittest
from unittest.mock import patch

from scripts.bls_private_preflight import check_origin, main
from scripts.deploy_bls_cutover import PUBLIC

COMMIT = "a" * 40
PRIVATE_SHA = "b" * 40
DIGEST = "c" * 64


def origin():
    return {
        "GITHUB_SHA": COMMIT,
        "GITHUB_REPOSITORY": PUBLIC,
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_ACTOR": PUBLIC.split("/")[0],
        "GITHUB_RUN_ATTEMPT": "1",
        "BR_RELEASE_PACKAGE": "BLS",
        "BR_RELEASE_MODE": "preflight",
        "PRIVATE_SHA": "",
        "REQUESTED_CANDIDATE": "",
    }


class PrivatePreflightTests(unittest.TestCase):
    def test_exact_origin(self):
        self.assertEqual(check_origin(origin()), COMMIT)
        for changes in (
            {"BR_RELEASE_MODE": "deploy"},
            {"BR_RELEASE_PACKAGE": "NBP"},
            {"GITHUB_REF": "refs/heads/feature"},
            {"GITHUB_RUN_ATTEMPT": "2"},
            {"PRIVATE_SHA": PRIVATE_SHA},
            {"REQUESTED_CANDIDATE": DIGEST},
        ):
            with self.assertRaises(ValueError):
                check_origin(origin() | changes)

    def test_preflight_has_no_deploy_and_rechecks_refs(self):
        with (
            patch.dict("os.environ", origin(), clear=True),
            patch("scripts.bls_private_preflight.exact_main") as public,
            patch("scripts.bls_private_preflight.verify_protection"),
            patch("scripts.bls_private_preflight.resolve_ci_run", return_value="1"),
            patch("scripts.bls_private_preflight.verify_main"),
            patch(
                "scripts.bls_private_preflight.private_api",
                return_value={"commit": {"sha": PRIVATE_SHA}},
            ),
            patch("scripts.bls_private_preflight.exact_private_main") as private,
            patch(
                "scripts.bls_private_preflight.prepare_candidate",
                return_value=("private SQL", "worker", {}, {"candidate_sha256": DIGEST}),
            ),
            patch("scripts.deploy_bls_cutover.psql") as sql,
            patch("builtins.print") as output,
        ):
            self.assertEqual(main(), 0)
            self.assertEqual(public.call_count, 2)
            self.assertEqual(private.call_count, 2)
            sql.assert_not_called()
            self.assertNotIn("private SQL", str(output.call_args_list))
            self.assertIn(DIGEST, str(output.call_args_list))
            private.side_effect = ValueError("private details")
            self.assertEqual(main(), 1)
            self.assertNotIn("private details", str(output.call_args_list))

    def test_preflight_separates_ci_failure_from_protection(self):
        with (
            patch.dict("os.environ", origin(), clear=True),
            patch("scripts.bls_private_preflight.exact_main"),
            patch("scripts.bls_private_preflight.verify_protection"),
            patch(
                "scripts.bls_private_preflight.resolve_ci_run",
                side_effect=ValueError("private diagnostic"),
            ),
            patch("scripts.bls_private_preflight.private_api") as private,
            patch("builtins.print") as output,
        ):
            self.assertEqual(main(), 1)
            private.assert_not_called()
            self.assertIn("PUBLIC_CI_NOT_READY_OR_FAILED", str(output.call_args_list))
            self.assertNotIn("private diagnostic", str(output.call_args_list))
