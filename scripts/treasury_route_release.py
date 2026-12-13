"""Guarded disabled Treasury route; copy only the verified project anon JWT."""

import re
from datetime import datetime

from scripts.release_evidence import SHA, digest, verify_main
from scripts.shared_scheduler_release import POST as SCHEDULER_POST
from scripts.treasury_bridge_release import BASE as BRIDGE_BASE
from scripts.treasury_bridge_release import POST as BRIDGE_POST
from scripts.treasury_bridge_release import SETUP

PACKAGE = "TREASURY_ROUTE"
SCOPE = "TREASURY_DISABLED_ROUTE_PRODUCTION_RELEASE_V1"
HEX = re.compile(r"[0-9a-f]{64}")
REVIEWS = {
    "exact_main_artifact",
    "hosted_test_e2e",
    "production_boundary",
    "anon_gateway_identity",
    "disabled_only",
}
TARGET = """SELECT set_config('br.release.project_ref', :'project_ref', true);
"""
# Reuse the exact bridge baseline except its pre-install route absence predicate.
ABSENCE_LINE = (
    "       OR EXISTS (SELECT 1 FROM vault.secrets WHERE name='br_control_treasury_route_v1')\n"
)
if BRIDGE_BASE.count(ABSENCE_LINE) != 1:
    raise ValueError("Treasury bridge baseline contract changed")
BASE = BRIDGE_BASE.replace(ABSENCE_LINE, "")

LOCK = """DO $guard$
BEGIN
    IF current_setting('br.release.project_ref') !~ '^[a-z0-9]{20}$'
       OR EXISTS (SELECT 1 FROM vault.secrets WHERE name='br_control_treasury_route_v1')
       OR NOT pg_try_advisory_xact_lock(hashtextextended('br.treasury.route.release',0))
    THEN RAISE EXCEPTION 'TREASURY_ROUTE_EXISTS_OR_TARGET'; END IF;
END;
$guard$;
"""

# Never emit the key, payload, config, or Vault function result.
CHECK_KEY = """SELECT decrypted_secret INTO STRICT gateway_jwt
    FROM vault.decrypted_secrets WHERE name='br_dol_edge_gateway_jwt_v1';
    IF coalesce(gateway_jwt,'') !~ '^[A-Za-z0-9_-]+[.][A-Za-z0-9_-]+[.][A-Za-z0-9_-]+$'
       OR octet_length(gateway_jwt)>2048
    THEN RAISE EXCEPTION 'TREASURY_ROUTE_GATEWAY_FORMAT'; END IF;
    payload_part := translate(split_part(gateway_jwt,'.',2),'-_','+/');
    payload := convert_from(decode(payload_part || repeat('=',(4-length(payload_part)%4)%4),
        'base64'),'UTF8')::jsonb;
    IF payload->>'role' IS DISTINCT FROM 'anon'
       OR payload->>'ref' IS DISTINCT FROM current_setting('br.release.project_ref')
       OR coalesce(payload->>'exp','') !~ '^[0-9]{1,12}$'
    THEN RAISE EXCEPTION 'TREASURY_ROUTE_GATEWAY_IDENTITY'; END IF;
    IF (payload->>'exp')::numeric <= extract(epoch FROM clock_timestamp())+86400
    THEN RAISE EXCEPTION 'TREASURY_ROUTE_GATEWAY_EXPIRY'; END IF;
    cfg := jsonb_build_object(
        'process_id','B.TREASURY.CAPTURE.001','source_profile','US_TREASURY_STATIC',
        'approved',true,'enabled',false,
        'project_url','https://' || current_setting('br.release.project_ref') || '.supabase.co',
        'anon_jwt',gateway_jwt,'due_hour_utc',0);
"""
DECLARATION = """DECLARE
    gateway_jwt text;
    payload_part text;
    payload jsonb;
    cfg jsonb;
"""
INSTALL = (
    "DO $install$\n"
    + DECLARATION
    + "BEGIN\n    "
    + CHECK_KEY
    + """    PERFORM vault.create_secret(cfg::text,'br_control_treasury_route_v1',
        'Treasury disabled route; separate activation required');
EXCEPTION WHEN OTHERS THEN
    RAISE EXCEPTION 'TREASURY_ROUTE_INSTALL_REJECTED';
END;
$install$;
"""
)
POST = (
    "DO $verify$\n"
    + DECLARATION
    + "    observed jsonb;\nBEGIN\n    "
    + CHECK_KEY
    + """    SELECT decrypted_secret::jsonb INTO STRICT observed
        FROM vault.decrypted_secrets WHERE name='br_control_treasury_route_v1';
    IF observed IS DISTINCT FROM cfg
    THEN RAISE EXCEPTION 'TREASURY_ROUTE_CONFIG_DRIFT'; END IF;
EXCEPTION WHEN OTHERS THEN
    RAISE EXCEPTION 'TREASURY_ROUTE_READBACK_REJECTED';
END;
$verify$;
"""
)


def make_forward(commit):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid Treasury route commit")
    return (
        "BEGIN;\n"
        + SETUP
        + TARGET
        + BASE
        + SCHEDULER_POST
        + BRIDGE_POST
        + LOCK
        + INSTALL
        + POST
        + BASE
        + SCHEDULER_POST
        + BRIDGE_POST
        + "COMMIT;\n"
    )


def make_readback():
    return (
        "BEGIN READ ONLY;\n"
        + SETUP
        + TARGET
        + BASE
        + SCHEDULER_POST
        + BRIDGE_POST
        + POST
        + "ROLLBACK;\n"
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
        or evidence["candidate_sha256"] != candidate
        or not HEX.fullmatch(candidate)
        or not re.fullmatch(r"[a-z0-9]{20}", evidence["project_ref"])
        or evidence["activation_allowed"] is not False
        or evidence["gateway_key_name"] != "br_dol_edge_gateway_jwt_v1"
        or any(
            not HEX.fullmatch(evidence[k])
            for k in ("bronze_catalog_sha256", "core_catalog_sha256", "legacy_catalog_sha256")
        )
    ):
        raise ValueError("Treasury route release identity")
    stamp = datetime.fromisoformat(evidence["reviewed_at"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 86400:
        raise ValueError("Treasury route evidence freshness")
    reviews = evidence["reviews"]
    if (
        not isinstance(reviews, dict)
        or set(reviews) != REVIEWS
        or not all(isinstance(value, str) and value.strip() for value in reviews.values())
        or not isinstance(evidence["rulesets"], dict)
    ):
        raise ValueError("Treasury route private review references")
