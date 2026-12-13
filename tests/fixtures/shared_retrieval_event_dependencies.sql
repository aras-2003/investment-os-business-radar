-- Isolated synthetic dependency. Never install on shared TEST or PROD.
-- DIRECT_ETFIQ_PAGE is a proposed transport, not an authorized runtime kind.
CREATE TABLE investment_os_internal.br_control_execution_v1 (
    execution_id uuid PRIMARY KEY,
    request_id bigint UNIQUE NOT NULL,
    transport_kind text NOT NULL,
    state text NOT NULL,
    requested_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    claimed_at timestamptz,
    finished_at timestamptz,
    result_ref uuid,
    reason text,
    CHECK (expires_at > requested_at)
);
