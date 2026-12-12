-- Shared execution metadata only; no source payloads, grants or active scheduler.
CREATE TABLE investment_os_internal.br_control_execution_v1 (
    execution_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    process_id text NOT NULL CHECK (process_id ~ '^[BSG][.][A-Z0-9_]+[.][A-Z0-9_]+[.][0-9]+$'),
    slot_at timestamptz NOT NULL,
    request_id bigint NOT NULL UNIQUE CHECK (request_id > 0),
    claim_sha256 text NOT NULL UNIQUE CHECK (claim_sha256 ~ '^[0-9a-f]{64}$'),
    requested_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    expires_at timestamptz NOT NULL,
    claimed_at timestamptz,
    finished_at timestamptz,
    state text NOT NULL DEFAULT 'REQUESTED',
    result_ref uuid,
    reason text,
    UNIQUE (process_id, slot_at),
    CHECK (slot_at <= requested_at AND expires_at > requested_at
        AND expires_at <= requested_at + interval '15 minutes'),
    CHECK (claimed_at IS NULL OR claimed_at BETWEEN requested_at AND expires_at),
    CHECK (finished_at IS NULL OR finished_at >= greatest(requested_at, claimed_at)),
    CHECK (
        (state = 'REQUESTED' AND finished_at IS NULL AND result_ref IS NULL AND reason IS NULL)
        OR (state = 'SUCCEEDED' AND claimed_at IS NOT NULL AND finished_at IS NOT NULL
            AND result_ref IS NOT NULL AND reason IS NULL)
        OR (state = 'FAILED' AND finished_at IS NOT NULL AND result_ref IS NULL
            AND reason IS NOT NULL
            AND reason IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED','AUTHORIZATION_REVOKED'))
    )
);
ALTER TABLE investment_os_internal.br_control_execution_v1 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON investment_os_internal.br_control_execution_v1 FROM PUBLIC, anon, authenticated, service_role;
