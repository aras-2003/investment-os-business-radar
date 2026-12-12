-- Real registered control schema; synthetic states and no source payloads.
DO $test$
DECLARE
    t timestamptz := TIMESTAMPTZ '2024-01-02 12:00+00';
    first_id uuid;
    claim text := repeat('a',64);
    invalid record;
    rejected boolean;
    client text;
    relation_name text := 'investment_os_internal.br_control_execution_v1';
BEGIN
    IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid=relation_name::regclass)
    THEN RAISE EXCEPTION 'CONTROL_RLS'; END IF;
    FOR client IN SELECT unnest(ARRAY['anon','authenticated','service_role']) LOOP
        IF has_any_column_privilege(client,relation_name,'SELECT,INSERT,UPDATE')
           OR has_table_privilege(client,relation_name,'DELETE,TRUNCATE')
        THEN RAISE EXCEPTION 'CONTROL_ACL'; END IF;
    END LOOP;

    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES ('B.TEST.CAPTURE.001',t,1,claim,t,t+interval '2 minutes')
    RETURNING execution_id INTO first_id;
    IF first_id IS NULL THEN RAISE EXCEPTION 'CONTROL_ID'; END IF;
    FOR invalid IN SELECT * FROM (VALUES
        ('B.TEST.CAPTURE.001',t,2::bigint,repeat('b',64)),
        ('B.TEST.CAPTURE.002',t,1::bigint,repeat('b',64)),
        ('B.TEST.CAPTURE.002',t,2::bigint,claim),
        ('UNKNOWN',t,2::bigint,repeat('b',64)),
        ('B.TEST.CAPTURE.002',t,2::bigint,'invalid')
    ) AS cases(process,slot,request,digest)
    LOOP
        rejected := false;
        BEGIN
            INSERT INTO investment_os_internal.br_control_execution_v1
                (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
            VALUES (invalid.process,invalid.slot,invalid.request,invalid.digest,t,t+interval '2 minutes');
        EXCEPTION WHEN check_violation OR unique_violation THEN rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'CONTROL_IDENTITY_CONSTRAINT'; END IF;
    END LOOP;

    FOR invalid IN SELECT * FROM (VALUES
        ('FAILED',NULL::timestamptz,t,NULL::uuid,NULL::text,t+interval '2 minutes'),
        ('SUCCEEDED',NULL::timestamptz,t,gen_random_uuid(),NULL,t+interval '2 minutes'),
        ('REQUESTED',NULL::timestamptz,NULL::timestamptz,gen_random_uuid(),NULL,t+interval '2 minutes'),
        ('REQUESTED',t+interval '3 minutes',NULL::timestamptz,NULL::uuid,NULL,t+interval '2 minutes'),
        ('REQUESTED',NULL::timestamptz,NULL::timestamptz,NULL::uuid,NULL,t+interval '16 minutes'),
        ('UNKNOWN',NULL::timestamptz,NULL::timestamptz,NULL::uuid,NULL,t+interval '2 minutes')
    ) AS cases(state,claimed,finished,result_ref,reason,expires)
    LOOP
        rejected := false;
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1
            SET state=invalid.state,claimed_at=invalid.claimed,finished_at=invalid.finished,
                result_ref=invalid.result_ref,reason=invalid.reason,expires_at=invalid.expires
            WHERE execution_id=first_id;
        EXCEPTION WHEN check_violation THEN rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'CONTROL_STATE_CONSTRAINT'; END IF;
    END LOOP;

    UPDATE investment_os_internal.br_control_execution_v1
    SET claimed_at=t+interval '1 second',finished_at=t+interval '2 seconds',
        state='SUCCEEDED',result_ref=gen_random_uuid()
    WHERE execution_id=first_id;
    IF NOT EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE execution_id=first_id AND state='SUCCEEDED' AND result_ref IS NOT NULL)
    THEN RAISE EXCEPTION 'CONTROL_SUCCESS'; END IF;
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at,state,finished_at,reason)
    VALUES ('B.TEST.CAPTURE.002',t,2,repeat('b',64),t,t+interval '2 minutes',
        'FAILED',t+interval '3 minutes','RESPONSE_EXPIRED');
    IF (SELECT count(*) FROM investment_os_internal.br_control_execution_v1) <> 2
    THEN RAISE EXCEPTION 'CONTROL_TERMINAL_ROWS'; END IF;
    -- The isolated test owner may clear synthetic rows; runtime clients have no such grant.
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=first_id;
    DELETE FROM investment_os_internal.br_control_execution_v1
    WHERE process_id='B.TEST.CAPTURE.002' AND request_id=2;
END;
$test$;
