-- Add only the bounded BLS single-response transport; preserve existing routes and global request uniqueness.
ALTER TABLE investment_os_internal.br_control_execution_v1
    ADD COLUMN occurrence_ids bigint[],
    ADD COLUMN expected_period date,
    ADD COLUMN release_reference text,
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
    ),
    ADD CONSTRAINT control_execution_terminal CHECK (
        (state='REQUESTED' AND finished_at IS NULL AND result_ref IS NULL AND reason IS NULL)
        OR (
            state='SUCCEEDED' AND finished_at IS NOT NULL AND result_ref IS NOT NULL AND reason IS NULL
            AND (transport_kind IN ('DIRECT_PAIR','DIRECT_SINGLE') OR claimed_at IS NOT NULL)
        )
        OR (
            state='FAILED' AND finished_at IS NOT NULL AND result_ref IS NULL
            AND reason IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED','AUTHORIZATION_REVOKED')
            AND reason IS NOT NULL
        )
    ),
    ADD CONSTRAINT control_execution_bls_scope CHECK (
        (
            transport_kind<>'DIRECT_SINGLE'
            AND occurrence_ids IS NULL AND expected_period IS NULL AND release_reference IS NULL
        )
        OR (
            transport_kind='DIRECT_SINGLE' AND occurrence_ids IS NOT NULL
            AND array_ndims(occurrence_ids)=1 AND array_lower(occurrence_ids,1)=1
            AND cardinality(occurrence_ids)=3 AND array_position(occurrence_ids,NULL) IS NULL
            AND occurrence_ids[1]>0 AND occurrence_ids[1]<occurrence_ids[2]
            AND occurrence_ids[2]<occurrence_ids[3]
            AND expected_period IS NOT NULL AND expected_period<expected_date
            AND expected_period=(date_trunc('month',expected_period)+interval '1 month'-interval '1 day')::date
            AND release_reference IS NOT NULL AND length(release_reference) BETWEEN 1 AND 256
            AND btrim(release_reference)=release_reference
        )
    );

CREATE FUNCTION investment_os_internal.br_control_guard_bls_scope_v1()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=''
AS $function$
BEGIN
    IF (OLD.transport_kind='DIRECT_SINGLE' OR NEW.transport_kind='DIRECT_SINGLE')
       AND ROW(OLD.execution_id,OLD.process_id,OLD.slot_at,OLD.request_id,OLD.requested_at,
           OLD.expires_at,OLD.transport_kind,OLD.response_role,OLD.expected_date,
           OLD.occurrence_ids,OLD.expected_period,OLD.release_reference)
       IS DISTINCT FROM ROW(NEW.execution_id,NEW.process_id,NEW.slot_at,NEW.request_id,NEW.requested_at,
           NEW.expires_at,NEW.transport_kind,NEW.response_role,NEW.expected_date,
           NEW.occurrence_ids,NEW.expected_period,NEW.release_reference)
    THEN RAISE EXCEPTION 'BLS_EXECUTION_SCOPE_IMMUTABLE'; END IF;
    RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_guard_bls_scope_v1()
    FROM PUBLIC, anon, authenticated, service_role;
CREATE TRIGGER br_control_guard_bls_scope_v1
BEFORE UPDATE ON investment_os_internal.br_control_execution_v1
FOR EACH ROW EXECUTE FUNCTION investment_os_internal.br_control_guard_bls_scope_v1();
