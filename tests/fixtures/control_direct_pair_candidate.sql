-- Run in a transaction; synthetic executions only. No HTTP, source data or runtime activation.
DO $test$
DECLARE
    t timestamptz := statement_timestamp();
    edge uuid;
    paired uuid;
    bad text;
    rejected boolean;
    first_id bigint := 900000000000001;
    second_id bigint := 900000000000002;
    third_id bigint := 900000000000003;
BEGIN
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES ('B.CI.EDGE.001',t,first_id,encode(sha256(convert_to('ci-claim','UTF8')),'hex'),
        t,t+interval '2 minutes')
    RETURNING execution_id INTO edge;
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,secondary_request_id,response_role,secondary_response_role,
         transport_kind,expected_date,occurrence_id,requested_at,expires_at)
    VALUES ('B.CI.PAIR.001',t,second_id,third_id,'API','HTML','DIRECT_PAIR',
        DATE '2024-01-02',1,t,t+interval '2 minutes')
    RETURNING execution_id INTO paired;
    IF NOT EXISTS (
        SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE execution_id=edge AND transport_kind='EDGE_CLAIM' AND response_role='RECEIPT'
    ) THEN RAISE EXCEPTION 'LEGACY_DEFAULT_CHANGED'; END IF;
    FOR bad IN SELECT unnest(ARRAY[
        'primary_reuses_secondary','secondary_reuses_primary','same_id','missing_role',
        'missing_date','fake_claim','legacy_without_claim','legacy_success_without_claim'
    ]) LOOP
        rejected:=false;
        BEGIN
            CASE bad
            WHEN 'primary_reuses_secondary' THEN
                UPDATE investment_os_internal.br_control_execution_v1 SET request_id=third_id
                WHERE execution_id=edge;
            WHEN 'secondary_reuses_primary' THEN
                UPDATE investment_os_internal.br_control_execution_v1 SET secondary_request_id=first_id
                WHERE execution_id=paired;
            WHEN 'same_id' THEN
                UPDATE investment_os_internal.br_control_execution_v1 SET secondary_request_id=second_id
                WHERE execution_id=paired;
            WHEN 'missing_role' THEN
                UPDATE investment_os_internal.br_control_execution_v1 SET secondary_response_role=NULL
                WHERE execution_id=paired;
            WHEN 'missing_date' THEN
                UPDATE investment_os_internal.br_control_execution_v1 SET expected_date=NULL
                WHERE execution_id=paired;
            WHEN 'fake_claim' THEN
                UPDATE investment_os_internal.br_control_execution_v1 SET claimed_at=t
                WHERE execution_id=paired;
            WHEN 'legacy_without_claim' THEN
                UPDATE investment_os_internal.br_control_execution_v1 SET claim_sha256=NULL
                WHERE execution_id=edge;
            WHEN 'legacy_success_without_claim' THEN
                UPDATE investment_os_internal.br_control_execution_v1
                SET state='SUCCEEDED',finished_at=t,result_ref=gen_random_uuid()
                WHERE execution_id=edge;
            END CASE;
        EXCEPTION WHEN check_violation OR exclusion_violation OR unique_violation THEN
            rejected:=true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'CONTROL_PAIR_NEGATIVE_ACCEPTED_%',bad; END IF;
    END LOOP;
    IF investment_os_internal.br_control_claim_execution_v1(
        paired,'B.CI.PAIR.001',repeat('0',64)
    ) THEN RAISE EXCEPTION 'PAIR_CLAIM_ACCEPTED'; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE execution_id=paired AND state='REQUESTED' AND claimed_at IS NULL
          AND claim_sha256 IS NULL AND request_id=second_id AND secondary_request_id=third_id
    ) THEN RAISE EXCEPTION 'PAIR_IDENTITY_CHANGED'; END IF;
    IF NOT (SELECT relrowsecurity FROM pg_class
        WHERE oid='investment_os_internal.br_control_execution_v1'::regclass)
       OR EXISTS (
           SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
           AND has_table_privilege(oid,'investment_os_internal.br_control_execution_v1',
               'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
       ) THEN RAISE EXCEPTION 'PAIR_ACL'; END IF;
END
$test$;
