"""BLS current activation: exact-main evidence, no release authorization by itself."""

import re
from datetime import datetime

from scripts.bls_current_activation_candidate import (
    SETTINGS,
    function_checks,
    make_candidate,
    make_forward,
    source_files,
)
from scripts.release_evidence import SHA, digest, read_commit_file, verify_main

PACKAGE = "BLS_CURRENT_ACTIVATION"
SCOPE = "BLS_CURRENT_ACTIVATION_PRODUCTION_RELEASE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
REVIEWS = {
    "exact_main_artifact",
    "hosted_test_atomic_rollback",
    "canonical_success_and_failure_parity",
    "production_monitoring_compatibility",
    "legacy_scheduler_and_acl_preservation",
    "source_scope_owner_authority",
    "managed_egress_scope",
}
READBACK = """BEGIN READ ONLY;
SET LOCAL search_path=pg_catalog;
SELECT jsonb_build_object(
    'legacy_after',encode(sha256(convert_to(pg_get_functiondef(
        'radar_runtime.macro_html_tick_v1()'::regprocedure),'UTF8')),'hex'),
    'attempt_after',encode(sha256(convert_to(pg_get_functiondef(
        'radar_runtime.bind_attempt_archive_identity_v1()'::regprocedure),'UTF8')),'hex'),
    'health_after',encode(sha256(convert_to(pg_get_functiondef(
        'radar_runtime.runtime_health_v1()'::regprocedure),'UTF8')),'hex'),
    'shared_active',(SELECT count(*)=1 FROM cron.job WHERE active
        AND jobname='business-radar-control-plane' AND schedule='*/5 * * * *'
        AND command='SELECT investment_os_internal.br_control_tick_v1();'),
    'macro_active',(SELECT count(*)=1 FROM cron.job WHERE active
        AND jobname='business-radar-macro-html-autonomous'
        AND command='select radar_runtime.macro_html_tick_v1();'),
    'report_active',(SELECT count(*)=1 FROM cron.job WHERE active
        AND jobname='business-radar-canonical-report'
        AND command='select radar_runtime.record_report_slot_v1();'),
    'route_active',(SELECT count(*)=1 FROM vault.decrypted_secrets
        WHERE name='br_control_bls_current_route_v1'
          AND decrypted_secret::jsonb=jsonb_build_object('process_id','B.BLS.CAPTURE.001',
          'transport_kind','DIRECT_SINGLE','approved',true,'enabled',true,'legacy_sha256',
          encode(sha256(convert_to(pg_get_functiondef(
            'radar_runtime.macro_html_tick_v1()'::regprocedure),'UTF8')),'hex'))),
    'health_shared',(SELECT count(*)=1 FROM jsonb_array_elements(radar_runtime.runtime_health_v1()->'sources') x
        WHERE x->>'code'='BLS_EMP' AND x->>'jobname'='business-radar-control-plane'
        AND x->'active'='true'::jsonb AND x->>'runtime_status' NOT IN ('DISABLED','BLOCKED_CONFIG')));
ROLLBACK;
"""


def make_readback(commit):
    sources, _ = source_files(commit, read_commit_file)
    return READBACK.replace(
        "SET LOCAL search_path=pg_catalog;\n",
        "SET LOCAL search_path=pg_catalog;\n" + function_checks(sources) + "\n",
        1,
    )


def candidate_digest(commit):
    return digest(make_forward(commit).encode())


def verify(repo, commit, run_id):
    verify_main(repo, commit, run_id)
    return candidate_digest(commit)


def validate_evidence(evidence, commit, candidate, now):
    if (
        evidence["scope"] != SCOPE
        or not SHA.fullmatch(commit)
        or evidence["commit"] != commit
        or not HEX.fullmatch(candidate)
        or evidence["candidate_sha256"] != candidate
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or any(not HEX.fullmatch(evidence[k]) for k in SETTINGS)
        or evidence["rehearsal_sha256"] != digest(make_candidate(commit).encode())
    ):
        raise ValueError("BLS activation evidence identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("BLS activation evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
        or not isinstance(evidence["managed_egress"], dict)
    ):
        raise ValueError("BLS activation private review references")


def validate_readback(row, evidence):
    if row != {
        "legacy_after": evidence["macro_html_tick_v1_after"],
        "attempt_after": evidence["bind_attempt_archive_identity_v1_after"],
        "health_after": evidence["runtime_health_v1_after"],
        "shared_active": True,
        "macro_active": True,
        "report_active": True,
        "route_active": True,
        "health_shared": True,
    }:
        raise ValueError("BLS committed readback")
