"""Read-only protected BLS package build; no database credentials or execution."""

import os
import subprocess
import zipfile

from scripts.check_package_cd_protection import exact_main, verify_protection
from scripts.deploy_bls_cutover import PUBLIC, exact_private_main, prepare_candidate, private_api
from scripts.private_release_registry import read_envelope
from scripts.release_evidence import SHA, verify_main
from scripts.resolve_package_release import resolve_ci_run


def check_origin(environ):
    commit = environ["GITHUB_SHA"]
    if (
        environ["GITHUB_REPOSITORY"] != PUBLIC
        or environ["GITHUB_REF"] != "refs/heads/main"
        or environ["GITHUB_EVENT_NAME"] != "workflow_dispatch"
        or environ["GITHUB_ACTOR"] != PUBLIC.split("/")[0]
        or environ["GITHUB_RUN_ATTEMPT"] != "1"
        or environ["BR_RELEASE_PACKAGE"] != "BLS"
        or environ["BR_RELEASE_MODE"] != "preflight"
        or environ.get("PRIVATE_SHA")
        or environ.get("REQUESTED_CANDIDATE")
        or not SHA.fullmatch(commit)
    ):
        raise ValueError("invalid private preflight origin")
    return commit


def main():
    stage = "RUN_ORIGIN"
    try:
        commit = check_origin(os.environ)
        stage = "PUBLIC_MAIN_CI_PROTECTION"
        exact_main(commit)
        verify_protection(PUBLIC)
        run_id = resolve_ci_run(PUBLIC, commit)
        verify_main(PUBLIC, commit, run_id)
        stage = "PRIVATE_TOKEN_OR_MAIN"
        branch = private_api("branches/main")
        private = branch["commit"]["sha"]
        exact_private_main(private)
        stage = "PRIVATE_REGISTRY"
        if os.environ.get("BR_RELEASE_EVIDENCE_SOURCE") != "private_git":
            raise ValueError("private registry not selected")
        # Historical NBP evidence qualifies read/format only, not freshness or replay.
        read_envelope("NBP")
        print("PASS: configured private release registry read")
        stage = "PRIVATE_PACKAGE_REHEARSAL"
        _, _, _, metadata = prepare_candidate(commit, private)
        stage = "MAIN_DRIFT"
        exact_main(commit)
        exact_private_main(private)
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
        zipfile.BadZipFile,
    ):
        print(f"BLOCKED: BLS_PREFLIGHT_{stage} (details redacted)")
        return 1
    print("PASS: BLS private token and exact rehearsed SQL")
    print(f"Public main: {commit}")
    print(f"Private main: {private}")
    print(f"Candidate ZIP SHA256: {metadata['candidate_sha256']}")
    print("PROD NOT AUTHORIZED: separate reviewed evidence and deploy approval required")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
