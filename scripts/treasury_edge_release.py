"""Pinned public Treasury Edge worker, without activation authority."""

import io
import re
import zipfile
from datetime import datetime

from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "TREASURY_EDGE"
SCOPE = "TREASURY_EDGE_TRANSPORT_PRODUCTION_RELEASE_V1"
SLUG = "br-treasury-worker-v1"
TEST_SLUG = "br-treasury-worker-v1-cd-test"
ENTRYPOINT = "treasury_worker_entrypoint_v1.ts"
PINNED = {
    ENTRYPOINT: "117a1f2798310b71b394a88b3df643213305265bdd92da340d247e41d9c52370",
    "treasury_worker_v1.ts": "3025caf70690ac73e46eedab42e1d1c042403b413a27cc193a61a24b3cda5330",
}
SOURCE = tuple(PINNED)
MANIFEST = "".join(f"{name}:{sha}\n" for name, sha in sorted(PINNED.items()))
CANDIDATE_SHA256 = digest(MANIFEST.encode())


def prepare(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid Treasury worker commit")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, expected in sorted(PINNED.items()):
            raw = read(commit, "infrastructure/supabase/" + name)
            if not 0 < len(raw) <= 128 * 1024 or digest(raw) != expected:
                raise ValueError("Treasury worker source drift")
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, raw)
    return stream.getvalue()


REVIEWS = {
    "hosted_test_source_parity",
    "management_api_test",
    "artifact_identity",
    "production_target",
    "transport_only",
}


def candidate_digest(commit):
    prepare(commit)
    return CANDIDATE_SHA256


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or not SHA.fullmatch(commit)
        or evidence["commit"] != commit
        or candidate != CANDIDATE_SHA256
        or evidence["candidate_sha256"] != candidate
        or evidence["test_candidate_sha256"] != candidate
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["activation_allowed"] is not False
        or evidence["management_api_test_status"] != "PASS"
    ):
        raise ValueError("Treasury Edge release identity or qualification")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Treasury Edge evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Treasury Edge private review references")
