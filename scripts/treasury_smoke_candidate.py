"""Bounded Treasury-only smoke candidate; not admitted to production CD."""

import json
from uuid import UUID

from scripts.release_evidence import SHA, digest
from scripts.treasury_bridge_release import POST as BRIDGE_POST
from scripts.treasury_route_release import BASE, POST, SCHEDULER_POST, SETUP, TARGET

# First execution only. Never invoke the shared tick or enable its cron job.
PREFIX = SETUP + TARGET + SCHEDULER_POST + BRIDGE_POST + POST
DISPATCH = """DO $smoke$
DECLARE
    route_id uuid;
    cfg jsonb;
    outcome jsonb;
BEGIN
    IF NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended('B.TREASURY.CAPTURE.001',0))
       OR NOT pg_try_advisory_xact_lock(hashtextextended('B.NBP.CAPTURE.001',0))
    THEN RAISE EXCEPTION 'TREASURY_SMOKE_LOCK'; END IF;
    SELECT id,decrypted_secret::jsonb INTO STRICT route_id,cfg
        FROM vault.decrypted_secrets WHERE name='br_control_treasury_route_v1';
    IF cfg->'enabled' IS DISTINCT FROM 'false'::jsonb
       OR cfg->'approved' IS DISTINCT FROM 'true'::jsonb
    THEN RAISE EXCEPTION 'TREASURY_SMOKE_ROUTE'; END IF;
    -- Both writes and the enqueue are in one transaction. Other sessions
    -- never see an enabled route. The worker claims only after commit.
    PERFORM vault.update_secret(route_id,jsonb_set(cfg,'{enabled}','true')::text);
    outcome := investment_os_internal.br_control_dispatch_execution_v1(
        'B.TREASURY.CAPTURE.001');
    IF outcome->>'status' IS DISTINCT FROM 'REQUESTED'
       OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1)<>1
       OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
          WHERE execution_id=(outcome->>'execution_id')::uuid
            AND process_id='B.TREASURY.CAPTURE.001' AND state='REQUESTED')
    THEN RAISE EXCEPTION 'TREASURY_SMOKE_DISPATCH'; END IF;
    PERFORM vault.update_secret(route_id,cfg::text);
EXCEPTION WHEN OTHERS THEN
    RAISE EXCEPTION 'TREASURY_SMOKE_DISPATCH_REJECTED';
END;
$smoke$;
"""

EMPTY = "       OR EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1)\n"
if BASE.count(EMPTY) != 1:
    raise ValueError("Treasury smoke baseline contract changed")
AFTER_BASE = BASE.replace(EMPTY, "")
BIND = """SELECT set_config('br.release.execution_id', :'execution_id', true);
DO $bind$
BEGIN
    IF (SELECT count(*) FROM investment_os_internal.br_control_execution_v1)<>1
       OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
          WHERE execution_id=current_setting('br.release.execution_id')::uuid
            AND process_id='B.TREASURY.CAPTURE.001')
    THEN RAISE EXCEPTION 'TREASURY_SMOKE_BINDING'; END IF;
END;
$bind$;
"""
ID = """SELECT execution_id::text FROM investment_os_internal.br_control_execution_v1
WHERE process_id='B.TREASURY.CAPTURE.001' AND state='REQUESTED';
"""
FINALIZE = """SELECT investment_os_internal.br_control_finalize_execution_v2(
    current_setting('br.release.execution_id')::uuid)->>'status';
"""
READBACK = """SELECT jsonb_build_object(
    'execution_id',e.execution_id,'state',e.state,'claimed',e.claimed_at IS NOT NULL,
    'reason',e.reason,'capture_id',c.capture_id,
    'capture_sha256',c.body_sha256,'capture_bytes',octet_length(c.body),
    'capture_digest_ok',c.body_sha256=encode(sha256(c.body),'hex'),
    'source_profile',c.source_profile,'capture_retrieved_at',c.retrieved_at)
FROM investment_os_internal.br_control_execution_v1 e
LEFT JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=e.result_ref
WHERE e.execution_id=current_setting('br.release.execution_id')::uuid;
"""


def make_dispatch(commit):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid Treasury smoke commit")
    return "BEGIN;\n" + PREFIX + BASE + DISPATCH + PREFIX + AFTER_BASE + ID + "COMMIT;\n"


def make_finalize():
    return "BEGIN;\n" + PREFIX + AFTER_BASE + BIND + FINALIZE + "COMMIT;\n"


def make_readback():
    return "BEGIN READ ONLY;\n" + PREFIX + AFTER_BASE + BIND + READBACK + "ROLLBACK;\n"


def candidate_digest(commit):
    return digest((make_dispatch(commit) + make_finalize() + make_readback()).encode())


def execution_id(stdout):
    return str(UUID(stdout.strip().splitlines()[-1]))


def terminal_status(stdout):
    status = stdout.strip().splitlines()[-1]
    if status not in {"PENDING", "SUCCEEDED", "FAILED"}:
        raise ValueError("Unexpected Treasury smoke outcome")
    return status


def validate_readback(stdout, expected_id):
    row = json.loads(stdout.strip().splitlines()[-1])
    if (
        row["execution_id"] != expected_id
        or row["state"] != "SUCCEEDED"
        or row["claimed"] is not True
        or row["reason"] is not None
        or not row["capture_id"]
        or row["capture_digest_ok"] is not True
        or not 1 <= row["capture_bytes"] <= 65536
        or row["source_profile"] != "US_TREASURY_STATIC"
    ):
        raise ValueError("Treasury smoke acceptance failed")
    return row
