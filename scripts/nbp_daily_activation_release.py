"""Protected NBP daily activation identity and acceptance checks."""

import re
from datetime import datetime

from scripts.nbp_daily_activation_candidate import SETTINGS, make_candidate
from scripts.nbp_daily_core_candidate import TARGET_CATALOG
from scripts.release_evidence import SHA, digest, verify_main

PACKAGE = "NBP_DAILY_ACTIVATION"
SCOPE = "NBP_DAILY_ACTIVATION_PRODUCTION_RELEASE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
REVIEWS = {
    "exact_main_artifact",
    "hosted_test_atomic_rollback",
    "production_monitoring_compatibility",
    "source_scope_owner_authority",
    "legacy_scheduler_and_acl_preservation",
    "managed_egress_scope",
}
READBACK = f"""BEGIN READ ONLY;
SET LOCAL search_path=pg_catalog;
SELECT jsonb_build_object(
    'core',({TARGET_CATALOG}),
    'health_after',encode(sha256(convert_to(pg_get_functiondef(
        to_regprocedure('radar_runtime.runtime_health_v1()')),'UTF8')),'hex'),
    'report_after',encode(sha256(convert_to(pg_get_functiondef(
        to_regprocedure('radar_runtime.record_report_slot_v1()')),'UTF8')),'hex'),
    'shared_active',(SELECT count(*)=1 FROM cron.job
        WHERE jobname='business-radar-control-plane' AND active
          AND schedule='*/5 * * * *'
          AND command='SELECT investment_os_internal.br_control_tick_v1();'),
    'legacy_disabled',(SELECT count(*)=1 FROM cron.job
        WHERE jobname='business-radar-nbp-autonomous' AND NOT active
          AND schedule='2-59/5 * * * *'
          AND command='select radar_runtime.nbp_tick_v1(false);'),
    'report_active',(SELECT count(*)=1 FROM cron.job
        WHERE jobname='business-radar-canonical-report' AND active
          AND schedule='27,57 * * * *'
          AND command='select radar_runtime.record_report_slot_v1();'),
    'route_active',(SELECT count(*)=1 FROM vault.decrypted_secrets
        WHERE name='br_control_nbp_daily_route_v1'
          AND decrypted_secret::jsonb=jsonb_build_object('process_id','B.NBP.CAPTURE.001',
          'transport_kind','DIRECT_PAIR','approved',true,'enabled',true)),
    'enabled',(SELECT count(*) FROM public.market_indicators
        WHERE indicator_code LIKE 'DR_RAW_NBP_%' AND is_enabled),
    'providers',(SELECT count(*) FROM public.market_source_candidates
        WHERE provider='NBP official Table A API + HTML daily' AND automation_status='APPROVED'),
    'pending',(SELECT count(*) FROM investment_os_internal.br_control_execution_v1
        WHERE state='REQUESTED'),
    'health_shared',(SELECT count(*)=1
        FROM jsonb_array_elements(radar_runtime.runtime_health_v1()->'sources') x
        WHERE x->>'code'='NBP_FX' AND x->>'jobname'='business-radar-control-plane'
          AND x->'active'='true'::jsonb));
ROLLBACK;
"""


def make_forward(commit, read=None):
    sql = make_candidate(commit) if read is None else make_candidate(commit, read)
    if not sql.endswith("ROLLBACK;\n") or "COMMIT;" in sql:
        raise ValueError("Invalid activation transaction boundary")
    return sql.removesuffix("ROLLBACK;\n") + "COMMIT;\n"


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
        raise ValueError("NBP activation evidence identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("NBP activation evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
        or not isinstance(evidence["managed_egress"], dict)
    ):
        raise ValueError("NBP activation private review references")


def validate_readback(row, evidence):
    if row != {
        "core": evidence["core"],
        "health_after": evidence["health_after"],
        "report_after": evidence["report_after"],
        "shared_active": True,
        "legacy_disabled": True,
        "report_active": True,
        "route_active": True,
        "enabled": 6,
        "providers": 5,
        "pending": 0,
        "health_shared": True,
    }:
        raise ValueError("NBP activation committed readback")
