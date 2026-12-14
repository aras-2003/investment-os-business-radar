-- TEST-only execution schema v4; preserve v3 and reserve only four ETFIQ pages.
ALTER TABLE investment_os_internal.br_control_execution_v1
    ADD COLUMN etfiq_dispatch_key text,
    ADD COLUMN etfiq_scope jsonb,
    DROP CONSTRAINT control_execution_transport,
    DROP CONSTRAINT control_execution_terminal,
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
        OR (
            transport_kind='DIRECT_SINGLE' AND process_id='B.BLS.CAPTURE.001'
            AND response_role='API' AND expected_date IS NOT NULL
            AND occurrence_id IS NULL AND secondary_request_id IS NULL
            AND secondary_response_role IS NULL AND claim_sha256 IS NULL AND claimed_at IS NULL
        )
        OR (
            transport_kind='DIRECT_ETFIQ_PAGE'
            AND process_id IN ('B.ETFIQ.SECTOR.001','B.ETFIQ.VOO.001',
                'B.ETFIQ.RSP_IVV.001','B.ETFIQ.SPY.001')
            AND response_role='PAGE' AND expected_date IS NULL AND occurrence_id IS NULL
            AND secondary_request_id IS NULL AND secondary_response_role IS NULL
            AND claim_sha256 IS NULL AND claimed_at IS NULL
        )
    ),
    ADD CONSTRAINT control_execution_terminal CHECK (
        (state='REQUESTED' AND finished_at IS NULL AND result_ref IS NULL AND reason IS NULL)
        OR (
            state='SUCCEEDED' AND finished_at IS NOT NULL AND result_ref IS NOT NULL AND reason IS NULL
            AND (transport_kind IN ('DIRECT_PAIR','DIRECT_SINGLE','DIRECT_ETFIQ_PAGE') OR claimed_at IS NOT NULL)
        )
        OR (
            state='FAILED' AND finished_at IS NOT NULL AND result_ref IS NULL
            AND reason IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED','AUTHORIZATION_REVOKED')
            AND reason IS NOT NULL
        )
    );
ALTER TABLE investment_os_internal.br_control_execution_v1
    ADD CONSTRAINT control_execution_etfiq_scope CHECK (
        (
            transport_kind<>'DIRECT_ETFIQ_PAGE'
            AND etfiq_dispatch_key IS NULL AND etfiq_scope IS NULL
        )
        OR (
            transport_kind='DIRECT_ETFIQ_PAGE'
            AND etfiq_dispatch_key IS NOT NULL
            AND etfiq_dispatch_key='AUTO-ETFIQ-'||to_char(slot_at AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI')
            AND etfiq_scope IS NOT NULL AND jsonb_typeof(etfiq_scope)='array'
            AND octet_length(etfiq_scope::text)<=262144
            AND CASE WHEN jsonb_typeof(etfiq_scope)='array'
                THEN jsonb_array_length(etfiq_scope) BETWEEN 1 AND 512 ELSE false END
        )
    );
