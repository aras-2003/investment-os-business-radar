-- TEST qualification of one shared control-attempt relation; not admitted application DDL.
CREATE TABLE investment_os_internal.br_bronze_control_attempt_v1 (
    attempt_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_profile text NOT NULL CHECK (source_profile = 'US_TREASURY_STATIC'),
    slot_date date NOT NULL,
    request_id bigint NOT NULL UNIQUE CHECK (request_id > 0),
    requested_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    state text NOT NULL DEFAULT 'REQUESTED',
    finished_at timestamptz,
    capture_id uuid REFERENCES investment_os_internal.br_bronze_capture_v1(capture_id),
    reason text,
    UNIQUE (source_profile, slot_date),
    CHECK (slot_date = (requested_at AT TIME ZONE 'UTC')::date),
    CHECK (expires_at > requested_at AND expires_at <= requested_at + interval '2 minutes'),
    CHECK (
        (state = 'REQUESTED' AND finished_at IS NULL AND capture_id IS NULL AND reason IS NULL)
        OR (state = 'CAPTURED' AND finished_at IS NOT NULL AND capture_id IS NOT NULL AND reason IS NULL)
        OR (state = 'FAILED' AND finished_at IS NOT NULL AND capture_id IS NULL
            AND reason IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','PARSER_REJECTED'))
    )
);
ALTER TABLE investment_os_internal.br_bronze_control_attempt_v1 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON investment_os_internal.br_bronze_control_attempt_v1
    FROM PUBLIC, anon, authenticated, service_role;
