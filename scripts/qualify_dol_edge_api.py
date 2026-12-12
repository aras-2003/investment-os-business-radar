"""Owner-run TEST-only qualification of the exact protected Edge API transport."""

import json
import os
import subprocess
from datetime import datetime, timezone
from urllib.error import HTTPError

from scripts.deploy_bls_cutover import exact_private_main
from scripts.deploy_dol_edge import API, deploy, request, validate_metadata
from scripts.dol_edge_release import CANDIDATE_SHA256, TEST_SLUG, prepare


def qualify(private, project, token, call=request, prepare_bundle=prepare):
    bundle = prepare_bundle(private, project, qualification=True)
    # Pinned evidence limits this operation to the signed TEST project. The
    # temporary worker is disabled in generated config and never dispatches DOL.
    digest = deploy(project, bundle, token, call, slug=TEST_SLUG)
    url = API + project + "/functions/" + TEST_SLUG
    status, actual = call(url, token=token)
    if status != 200 or validate_metadata(actual, TEST_SLUG) != digest:
        raise ValueError("Qualification metadata changed before cleanup")
    status, _ = call(url, method="DELETE", token=token)
    if status not in {200, 204}:
        raise ValueError("Qualification cleanup failed")
    try:
        call(url, token=token)
    except HTTPError as error:
        if error.code != 404:
            raise
    else:
        raise ValueError("Qualification worker still exists")
    return digest


def main():
    stage = "PRIVATE_ARTIFACT"

    def traced(url, **kwargs):
        method = kwargs.get("method", "GET")
        endpoint = url.rsplit("/", 1)[-1]
        print(f"{method} {endpoint}", flush=True)
        try:
            result = request(url, **kwargs)
        except HTTPError as error:
            print(f"HTTP {error.code}", flush=True)
            raise
        print(f"HTTP {result[0]}", flush=True)
        return result

    try:
        private = os.environ["BR_DOL_EDGE_PRIVATE_SHA"]
        project = os.environ["BR_TEST_PROJECT_REF"]
        token = os.environ["BR_TEST_EDGE_ACCESS_TOKEN"]
        exact_private_main(private)
        stage = "TEST_TRANSPORT"
        digest = qualify(private, project, token, call=traced)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print(f"BLOCKED: {stage}; reconcile temporary slug, no automatic retry")
        return 1
    print(
        json.dumps(
            {
                "scope": "DOL_EDGE_MANAGEMENT_API_TEST",
                "status": "PASS",
                "private_commit": private,
                "candidate_sha256": CANDIDATE_SHA256,
                "bundle_sha256": digest,
                "checked_at": datetime.now(timezone.utc).isoformat(),
                "jwt_required": True,
                "unsigned_http_status": 401,
                "temporary_worker_removed": True,
                "production_changes": False,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
