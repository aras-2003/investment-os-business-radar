-- BLS single-response scope is immutable; other transport identities and exclusion remain unchanged.
DO $test$
DECLARE
    t timestamptz := statement_timestamp()-interval '2 minutes';
    e uuid := gen_random_uuid();
    b uuid := gen_random_uuid();
    old_rows jsonb;
    old_count bigint;
    rejected integer := 0;
    mode text;
    ids bigint[];
BEGIN
    SELECT count(*),coalesce(jsonb_agg(to_jsonb(x) ORDER BY execution_id),'[]'::jsonb)
    INTO old_count,old_rows FROM investment_os_internal.br_control_execution_v1 x;
    INSERT INTO investment_os_internal.br_control_execution_v1
        (execution_id,process_id,slot_at,request_id,requested_at,expires_at,transport_kind,
        response_role,expected_date,expected_period,release_reference,occurrence_ids)
    VALUES(e,'B.BLS.CAPTURE.001',t,9223372036854775700,t,t+interval '10 minutes',
        'DIRECT_SINGLE','API',DATE '2026-02-06',DATE '2026-01-31','SYNTHETIC BLS',ARRAY[11,22,33]::bigint[]);
    FOREACH mode IN ARRAY ARRAY['missing','duplicate','unsorted','null','wrong_route','collision'] LOOP
        ids := CASE mode WHEN 'missing' THEN ARRAY[11,22]::bigint[]
            WHEN 'duplicate' THEN ARRAY[11,11,33]::bigint[]
            WHEN 'unsorted' THEN ARRAY[33,22,11]::bigint[]
            WHEN 'null' THEN ARRAY[11,22,NULL]::bigint[] ELSE ARRAY[11,22,33]::bigint[] END;
        BEGIN
            INSERT INTO investment_os_internal.br_control_execution_v1
                (process_id,slot_at,request_id,requested_at,expires_at,transport_kind,
                response_role,expected_date,expected_period,release_reference,occurrence_ids)
            VALUES(CASE WHEN mode='wrong_route' THEN 'B.NBP.CAPTURE.001' ELSE 'B.BLS.CAPTURE.001' END,
                t-interval '1 minute',CASE WHEN mode='collision' THEN 9223372036854775700
                    ELSE 9223372036854775701 END,t,t+interval '10 minutes',
                'DIRECT_SINGLE','API',DATE '2026-02-06',DATE '2026-01-31','SYNTHETIC BLS',ids);
            RAISE EXCEPTION 'BLS_SCOPE_NEGATIVE_ACCEPTED: %',mode;
        EXCEPTION WHEN check_violation OR unique_violation OR exclusion_violation THEN
            rejected := rejected+1;
        END;
    END LOOP;
    BEGIN
        UPDATE investment_os_internal.br_control_execution_v1
        SET occurrence_ids=ARRAY[11,22,44]::bigint[] WHERE execution_id=e;
        RAISE EXCEPTION 'BLS_SCOPE_MUTATION_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'BLS_EXECUTION_SCOPE_IMMUTABLE' THEN RAISE; END IF;
        rejected := rejected+1;
    END;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='SUCCEEDED',finished_at=t+interval '1 second',result_ref=b WHERE execution_id=e;
    IF rejected<>7 OR NOT EXISTS (
        SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE execution_id=e AND state='SUCCEEDED' AND result_ref=b AND claimed_at IS NULL
            AND occurrence_ids=ARRAY[11,22,33]::bigint[]
    ) OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1)<>old_count+1
       OR (SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY execution_id),'[]'::jsonb)
           FROM investment_os_internal.br_control_execution_v1 x WHERE execution_id<>e)
           IS DISTINCT FROM old_rows
       OR EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
           AND has_function_privilege(oid,'investment_os_internal.br_control_guard_bls_scope_v1()','EXECUTE'))
    THEN RAISE EXCEPTION 'BLS_SCOPE_PARITY'; END IF;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=e;
    RAISE NOTICE 'PASS: BLS scope, 7 rejection cases, successful terminal transition, existing ledger unchanged';
END;
$test$;
