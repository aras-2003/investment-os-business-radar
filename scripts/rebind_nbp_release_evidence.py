"""Carry fresh reviewed NBP evidence across non-NBP changes, never renew its age."""

import copy
import json
import subprocess
from datetime import datetime, timezone

from scripts.build_nbp_cutover import make_candidate
from scripts.release_evidence import SHA, digest
from scripts.release_packages import unwrap_evidence

# Only reviewed, non-executing test/doc and release-control changes may carry
# an existing NBP runtime review forward. Unknown changes require fresh review.
UNRELATED = {
    ".github/workflows/dol-live-qualification.yml",
    ".github/workflows/package-production.yml",
    "architecture/BRONZE-EVIDENCE-QUALIFICATION.md",
    "architecture/TREASURY-CANDIDATE.md",
    "architecture/migrations.json",
    "architecture/processes.json",
    "business-radar/bronze/treasury/parse_snapshot_v1.sql",
    "tests/fixtures/treasury_h15_comparison.sql",
    "tests/fixtures/treasury_snapshot_parity.sql",
    "tests/fixtures/treasury_static_target_rollback.sql",
    "tests/test_treasury_handoff_candidate.py",
    "tests/test_treasury_request_candidate.py",
    "tests/test_treasury_static_candidate.py",
    "tests/test_treasury_transport_candidate.py",
    "tests/test_treasury_xml_candidate.py",
    "architecture/DOL-DATED-RELEASE-CAPTURE.md",
    "architecture/NBP-PROTECTED-CD.md",
    "architecture/PACKAGE-PRODUCTION-CD.md",
    "architecture/RELEASE-POLICY.md",
    "scripts/check_package_cd_protection.py",
    "scripts/package_cd.py",
    "scripts/rebind_nbp_release_evidence.py",
    "scripts/resolve_package_release.py",
    "scripts/run_postgres_smoke.sh",
    "scripts/dol_release_capture.py",
    "scripts/probe_dol_live.py",
    "tests/fixtures/bronze_evidence_candidate.sql",
    "tests/fixtures/bronze_evidence_tests.sql",
    "tests/test_dol_release_capture.py",
    "tests/test_resolve_package_release.py",
    "tests/test_rebind_nbp_release_evidence.py",
}


def changed_paths(base, commit):
    subprocess.run(["git", "merge-base", "--is-ancestor", base, commit], check=True)
    raw = subprocess.check_output(
        ["git", "diff", "--name-only", "--no-renames", "-z", base, commit]
    )
    return set(raw.decode().rstrip("\0").split("\0")) - {""}


def rebind(raw, commit, candidate, now, paths=changed_paths, build=make_candidate):
    """The protected executor still checks live catalog, fingerprints and approval."""
    from scripts.deploy_nbp_cutover import validate_evidence

    document = json.loads(raw)
    base = document["evidence"]["commit"]
    old_digest = document["evidence"]["candidate_sha256"]
    if not SHA.fullmatch(base) or not SHA.fullmatch(commit):
        raise ValueError("Invalid baseline commit")
    evidence = unwrap_evidence(raw, "NBP", base, old_digest)
    validate_evidence(evidence, base, old_digest, now)
    if evidence["managed_egress"]["commit_sha"] != base:
        raise ValueError("Mismatched baseline egress")
    if base == commit:
        unwrap_evidence(raw, "NBP", commit, candidate)
        return raw
    if paths(base, commit) - UNRELATED:
        raise ValueError("Affected release scope changed")
    if digest(build(base)) != old_digest or digest(build(commit)) != candidate:
        raise ValueError("Reviewed artifact identity mismatch")
    # The ZIP's manifest binds commit; require identical executable SQL bytes.
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(build(base))) as previous:
        with zipfile.ZipFile(io.BytesIO(build(commit))) as current:
            for name in ("forward.sql", "rollback.sql"):
                if previous.read(name) != current.read(name):
                    raise ValueError("Executable bytes changed")
    updated = copy.deepcopy(document)
    updated["evidence"]["commit"] = commit
    updated["evidence"]["candidate_sha256"] = candidate
    updated["evidence"]["managed_egress"]["commit_sha"] = commit
    # Retain original reviewed_at, all dependency digests and human references.
    return json.dumps(updated)


def prepare_environment(environ):
    environ["BR_RELEASE_EVIDENCE"] = rebind(
        environ["BR_RELEASE_EVIDENCE"],
        environ["GITHUB_SHA"],
        environ["CANDIDATE_SHA256"],
        datetime.now(timezone.utc),
    )
