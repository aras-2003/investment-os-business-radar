"""Protected disabled-only NBP daily core release; no source or cron activation."""

import re
from datetime import datetime

from scripts.nbp_daily_core_candidate import TARGET_CATALOG, UNCHANGED_FUNCTIONS, make_forward
from scripts.release_evidence import SHA, digest, verify_main

PACKAGE = "NBP_DAILY_CORE"
SCOPE = "NBP_DAILY_DISABLED_CORE_PRODUCTION_RELEASE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
REVIEWS = {
    "exact_main_artifact",
    "hosted_test_rollback_and_catalog",
    "production_baseline_drift",
    "legacy_trigger_and_acl_preservation",
    "disabled_only_and_source_scope",
}
POST_IDENTITY = f"""DO $identity$
BEGIN
    IF ({TARGET_CATALOG}) IS DISTINCT FROM current_setting('br.release.expected_target')
       OR ({UNCHANGED_FUNCTIONS}) IS DISTINCT FROM current_setting('br.release.expected_legacy')
    THEN RAISE EXCEPTION 'NBP_DAILY_CORE_TARGET_IDENTITY'; END IF;
END
$identity$;
"""
READBACK = f"""BEGIN READ ONLY;
SET LOCAL search_path=pg_catalog;
SELECT jsonb_build_object(
    'target',({TARGET_CATALOG}),
    'legacy',({UNCHANGED_FUNCTIONS}),
    'inactive',(SELECT count(*)=1 FROM cron.job WHERE jobname='business-radar-control-plane'
        AND NOT active AND schedule='*/5 * * * *'
        AND command='SELECT investment_os_internal.br_control_tick_v1();'),
    'route_absent',NOT EXISTS(SELECT 1 FROM vault.secrets WHERE name='br_control_nbp_daily_route_v1'),
    'pending', (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
        WHERE state='REQUESTED'));
ROLLBACK;
"""


def make_release(commit, read=None):
    raw = make_forward(commit) if read is None else make_forward(commit, read)
    if not raw.endswith("COMMIT;\n"):
        raise ValueError("Missing transaction boundary")
    setup = """SELECT set_config('br.release.expected_target', :'expected_target', true);
SELECT set_config('br.release.expected_legacy', :'expected_legacy', true);
"""
    return raw.removesuffix("COMMIT;\n") + setup + POST_IDENTITY + "COMMIT;\n"


def candidate_digest(commit):
    return digest(make_release(commit).encode())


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
        or any(
            not HEX.fullmatch(evidence[k])
            for k in (
                "baseline_catalog_sha256",
                "test_baseline_sha256",
                "test_target_sha256",
                "legacy_functions_sha256",
            )
        )
    ):
        raise ValueError("NBP daily core evidence identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("NBP daily core evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("NBP daily core private review references")


def validate_readback(row, evidence):
    if row != {
        "target": evidence["test_target_sha256"],
        "legacy": evidence["legacy_functions_sha256"],
        "inactive": True,
        "route_absent": True,
        "pending": 0,
    }:
        raise ValueError("NBP daily core committed catalog drift")
