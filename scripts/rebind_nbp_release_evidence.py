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
    "scripts/private_release_registry.py",
    "tests/test_private_release_registry.py",
    "scripts/check_release_credentials.py",
    "tests/test_release_credentials.py",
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


class EvidenceError(ValueError):
    """Fixed diagnostic codes only; never include private evidence values."""


def changed_paths(base, commit):
    subprocess.run(["git", "merge-base", "--is-ancestor", base, commit], check=True)
    raw = subprocess.check_output(
        ["git", "diff", "--name-only", "--no-renames", "-z", base, commit]
    )
    return set(raw.decode().rstrip("\0").split("\0")) - {""}


def rebind(raw, commit, candidate, now, paths=changed_paths, build=make_candidate):
    """The protected executor still checks live catalog, fingerprints and approval."""
    from scripts.deploy_nbp_cutover import validate_evidence

    try:
        document = json.loads(raw)
        base = document["evidence"]["commit"]
        old_digest = document["evidence"]["candidate_sha256"]
    except (ValueError, KeyError, TypeError):
        raise EvidenceError("EVIDENCE_JSON_OR_ENVELOPE") from None
    if not SHA.fullmatch(base) or not SHA.fullmatch(commit):
        raise EvidenceError("EVIDENCE_BASELINE_IDENTITY")
    try:
        evidence = unwrap_evidence(raw, "NBP", base, old_digest)
        validate_evidence(evidence, base, old_digest, now)
    except (ValueError, KeyError, TypeError) as error:
        codes = {
            "private evidence freshness": "EVIDENCE_EXPIRED",
            "private dependency fingerprints": "EVIDENCE_DEPENDENCIES",
            "private review references": "EVIDENCE_REVIEW_REFERENCES",
        }
        raise EvidenceError(codes.get(str(error), "EVIDENCE_SCHEMA_OR_IDENTITY")) from None
    if evidence["managed_egress"]["commit_sha"] != base:
        raise EvidenceError("EVIDENCE_EGRESS_IDENTITY")
    if base == commit:
        unwrap_evidence(raw, "NBP", commit, candidate)
        return raw
    try:
        changed = paths(base, commit)
    except (OSError, subprocess.SubprocessError):
        raise EvidenceError("EVIDENCE_GIT_ANCESTRY") from None
    if changed - UNRELATED:
        raise EvidenceError("EVIDENCE_AFFECTED_SCOPE_CHANGED")
    if digest(build(base)) != old_digest:
        raise EvidenceError("EVIDENCE_BASELINE_ARTIFACT_MISMATCH")
    if digest(build(commit)) != candidate:
        raise EvidenceError("EVIDENCE_CURRENT_ARTIFACT_MISMATCH")
    # The ZIP's manifest binds commit; require identical executable SQL bytes.
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(build(base))) as previous:
        with zipfile.ZipFile(io.BytesIO(build(commit))) as current:
            for name in ("forward.sql", "rollback.sql"):
                if previous.read(name) != current.read(name):
                    raise EvidenceError("EVIDENCE_SQL_CHANGED")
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
