-- TEST-only candidate: extend one existing shared execution, not a second queue.
ALTER TABLE investment_os_internal.br_control_execution_v1
    ADD COLUMN transport_kind text NOT NULL DEFAULT 'EDGE_CLAIM',
    ADD COLUMN response_role text NOT NULL DEFAULT 'RECEIPT',
    ADD COLUMN secondary_request_id bigint,
    ADD COLUMN secondary_response_role text,
    ADD COLUMN expected_date date,
    ADD COLUMN occurrence_id bigint,
    ALTER COLUMN claim_sha256 DROP NOT NULL,
    DROP CONSTRAINT br_control_execution_v1_check3,
    ADD CONSTRAINT control_execution_transport CHECK (
        (
            transport_kind='EDGE_CLAIM'
            AND response_role='RECEIPT'
            AND secondary_request_id IS NULL
            AND secondary_response_role IS NULL
            AND expected_date IS NULL
            AND occurrence_id IS NULL
            AND claim_sha256 IS NOT NULL
        )
        OR (
            transport_kind='DIRECT_PAIR'
            AND expected_date IS NOT NULL
            AND occurrence_id IS NOT NULL
            AND occurrence_id > 0
            AND secondary_request_id IS NOT NULL
            AND secondary_request_id BETWEEN 1 AND 9223372036854775806
            AND secondary_request_id<>request_id
            AND response_role ~ '^[A-Z][A-Z0-9_]{0,31}$'
            AND secondary_response_role IS NOT NULL
            AND secondary_response_role ~ '^[A-Z][A-Z0-9_]{0,31}$'
            AND response_role<>secondary_response_role
            AND claim_sha256 IS NULL AND claimed_at IS NULL
        )
    ),
    ADD CONSTRAINT control_execution_request_bound CHECK (request_id<9223372036854775807),
    ADD CONSTRAINT control_execution_terminal CHECK (
        (state='REQUESTED' AND finished_at IS NULL AND result_ref IS NULL AND reason IS NULL)
        OR (
            state='SUCCEEDED' AND finished_at IS NOT NULL AND result_ref IS NOT NULL AND reason IS NULL
            AND (transport_kind='DIRECT_PAIR' OR claimed_at IS NOT NULL)
        )
        OR (
            state='FAILED' AND finished_at IS NOT NULL AND result_ref IS NULL
            AND reason IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED','AUTHORIZATION_REVOKED')
            AND reason IS NOT NULL
        )
    ),
    ADD CONSTRAINT control_execution_request_disjoint EXCLUDE USING gist (
        (CASE WHEN secondary_request_id IS NULL
            THEN int8multirange(int8range(request_id,request_id,'[]'))
            ELSE int8multirange(
                int8range(request_id,request_id,'[]'),
                int8range(secondary_request_id,secondary_request_id,'[]')
            )
        END) WITH &&
    );
