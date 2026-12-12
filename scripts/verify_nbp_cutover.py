"""Verify the separate NBP candidate against exact-main authoritative CI.

No release authorization or database access.
"""

import argparse
import io
import json
import re
import subprocess
import zipfile

from scripts.build_nbp_cutover import make_candidate
from scripts.release_evidence import MAX_BYTES, api, digest, verify_main


def validate_candidate_archive(raw, artifact, commit, run_id, attempt, expected):
    if (
        artifact.get("name") != f"nbp-cutover-candidate-{run_id}-{attempt}"
        or artifact.get("expired") is not False
        or str(artifact.get("workflow_run", {}).get("id")) != run_id
        or artifact.get("workflow_run", {}).get("head_sha") != commit
        or not re.fullmatch(r"sha256:[0-9a-f]{64}", artifact.get("digest") or "")
        or not 0 < len(raw) <= MAX_BYTES
        or digest(raw) != artifact["digest"].removeprefix("sha256:")
    ):
        raise ValueError("Invalid NBP artifact provenance")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members = archive.infolist()
        if (
            len(members) != 1
            or members[0].filename != "nbp-cutover.zip"
            or members[0].file_size > MAX_BYTES
        ):
            raise ValueError("Unexpected NBP artifact contents")
        inner = archive.read(members[0])
    if inner != expected:
        raise ValueError("NBP candidate differs from exact main")
    return digest(inner)


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    run = json.loads(api(repo, f"actions/runs/{run_id}"))
    attempt = run["run_attempt"]
    artifacts = json.loads(api(repo, f"actions/runs/{run_id}/artifacts?per_page=100"))
    rows = artifacts["artifacts"]
    matches = [
        row for row in rows if row.get("name") == f"nbp-cutover-candidate-{run_id}-{attempt}"
    ]
    if artifacts["total_count"] != len(rows) or len(matches) != 1:
        raise ValueError("Missing or ambiguous NBP artifact")
    artifact = matches[0]
    if (
        type(artifact.get("id")) is not int
        or artifact["id"] < 1
        or type(artifact.get("size_in_bytes")) is not int
        or not 0 < artifact["size_in_bytes"] <= MAX_BYTES
    ):
        raise ValueError("Invalid NBP artifact metadata")
    raw = api(repo, f"actions/artifacts/{artifact['id']}/zip")
    return validate_candidate_archive(
        raw, artifact, commit, run_id, attempt, make_candidate(commit)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repository", "commit", "run-id"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    try:
        candidate_digest = verify(args.repository, args.commit, args.run_id)
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
        zipfile.BadZipFile,
    ):
        print("BLOCKED: NBP candidate evidence invalid")
        return 1
    print(f"PASS: NBP exact-main candidate SHA256 {candidate_digest}; PROD NOT AUTHORIZED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
