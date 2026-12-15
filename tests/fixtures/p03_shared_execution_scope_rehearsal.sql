-- TEST REHEARSAL ONLY. No reservation trigger, source rights or routing.
ALTER TABLE p03_pkg_rehearsal.br_control_execution_v1
    ADD COLUMN sec_attempt_no integer,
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
        OR (
            transport_kind='DIRECT_SEC_INDEX'
            AND process_id='B.SEC.CAPTURE.001' AND response_role='INDEX'
            AND expected_date IS NOT NULL AND isfinite(expected_date)
            AND occurrence_id IS NULL AND secondary_request_id IS NULL
            AND secondary_response_role IS NULL AND claim_sha256 IS NULL AND claimed_at IS NULL
        )
    ),
    ADD CONSTRAINT control_execution_terminal CHECK (
        (state='REQUESTED' AND finished_at IS NULL AND result_ref IS NULL AND reason IS NULL)
        OR (
            state='SUCCEEDED' AND finished_at IS NOT NULL AND result_ref IS NOT NULL AND reason IS NULL
            AND (transport_kind IN ('DIRECT_PAIR','DIRECT_SINGLE','DIRECT_ETFIQ_PAGE','DIRECT_SEC_INDEX')
                OR claimed_at IS NOT NULL)
        )
        OR (
            state='FAILED' AND finished_at IS NOT NULL AND result_ref IS NULL
            AND reason IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED','AUTHORIZATION_REVOKED')
            AND reason IS NOT NULL
        )
    );
ALTER TABLE p03_pkg_rehearsal.br_control_execution_v1
    ADD CONSTRAINT control_execution_sec_scope CHECK (
        (
            transport_kind <> 'DIRECT_SEC_INDEX'
            AND process_id <> 'B.SEC.CAPTURE.001' AND sec_attempt_no IS NULL
        )
        OR (
            transport_kind = 'DIRECT_SEC_INDEX' AND process_id = 'B.SEC.CAPTURE.001'
            AND sec_attempt_no IS NOT NULL AND sec_attempt_no BETWEEN 1 AND 3
            AND isfinite(slot_at) AND isfinite(requested_at) AND isfinite(expires_at)
            AND expires_at = requested_at + interval '10 minutes'
            AND expected_date BETWEEN (requested_at AT TIME ZONE 'America/New_York')::date - 7
                AND (requested_at AT TIME ZONE 'America/New_York')::date - 1
            AND extract(isodow FROM expected_date) BETWEEN 1 AND 5
            AND (requested_at AT TIME ZONE 'America/New_York')::time >= time '04:00'
        )
    );
CREATE UNIQUE INDEX sec_date_attempt_unique ON p03_pkg_rehearsal.br_control_execution_v1
    (expected_date, sec_attempt_no) WHERE transport_kind = 'DIRECT_SEC_INDEX';
