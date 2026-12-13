-- Synthetic terminal guard proof; direct event inserts are TEST doubles only.
DO $test$
DECLARE
    t timestamptz:=date_trunc('minute',clock_timestamp())-interval '2 minutes';
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    e uuid;
    c uuid;
    wrong uuid;
    raw uuid;
    s jsonb:='[{"occurrence_id":15,"indicator_code":"DR_EQ_SPY_MA200_DISTANCE","source_date":"2024-01-12"}]';
    baseline int;
BEGIN
    SELECT count(*) INTO baseline FROM investment_os_internal.br_control_execution_v1;
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
    VALUES('B.ETFIQ.SPY.001',t,991001,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,s)
    RETURNING execution_id INTO e;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile,source_url,retrieved_at,media_type,parser_version,body)
    VALUES('ETFIQ_COMPUTED_PAGE_V1','https://etfiq.com/funds/spy/technical/',t,
        'application/vnd.br.etfiq-computed+json','1.0.0',convert_to('{"synthetic":"spy"}','UTF8'))
    RETURNING capture_id INTO c;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile,source_url,retrieved_at,media_type,parser_version,body)
    VALUES('ETFIQ_COMPUTED_PAGE_V1','https://etfiq.com/markets/',t,
        'application/vnd.br.etfiq-computed+json','1.0.0',convert_to('{"synthetic":"voo"}','UTF8'))
    RETURNING capture_id INTO wrong;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile,source_url,retrieved_at,media_type,parser_version,body)
    VALUES('US_TREASURY_STATIC','https://home.treasury.gov/sites/default/files/interest-rates/yield.xml',t,
        'application/xml','1.0.0',convert_to('<synthetic-p07-etfiq-guard/>','UTF8')) RETURNING capture_id INTO raw;
    BEGIN
        UPDATE investment_os_internal.br_control_execution_v1
        SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=c WHERE execution_id=e;
        RAISE EXCEPTION 'G2_UNBOUND_SUCCESS';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_EXECUTION_TERMINAL_EVENT' THEN RAISE; END IF;
    END;
    INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1
        (execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,retrieved_at)
    VALUES(e,991001,wrong,repeat('a',64),'DECODED_HTTP_TEXT_UTF8',t);
    BEGIN
        UPDATE investment_os_internal.br_control_execution_v1
        SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=wrong WHERE execution_id=e;
        RAISE EXCEPTION 'G2_WRONG_PAGE_SUCCESS';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_EXECUTION_TERMINAL_EVENT' THEN RAISE; END IF;
    END;
    UPDATE investment_os_internal.br_bronze_retrieval_event_v1 SET capture_id=raw WHERE execution_id=e;
    BEGIN
        UPDATE investment_os_internal.br_control_execution_v1
        SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=raw WHERE execution_id=e;
        RAISE EXCEPTION 'G2_WRONG_SOURCE_SUCCESS';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_EXECUTION_TERMINAL_EVENT' THEN RAISE; END IF;
    END;
    UPDATE investment_os_internal.br_bronze_retrieval_event_v1 SET capture_id=c WHERE execution_id=e;
    BEGIN
        UPDATE investment_os_internal.br_control_execution_v1
        SET state='FAILED',finished_at=clock_timestamp(),reason='ADAPTER_REJECTED' WHERE execution_id=e;
        RAISE EXCEPTION 'G2_FAILED_WITH_EVENT';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_EXECUTION_FAILURE_EVENT' THEN RAISE; END IF;
    END;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=c WHERE execution_id=e;
    BEGIN
        UPDATE investment_os_internal.br_control_execution_v1 SET result_ref=wrong WHERE execution_id=e;
        RAISE EXCEPTION 'G2_TERMINAL_MUTATION';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_EXECUTION_SCOPE_IMMUTABLE' THEN RAISE; END IF;
    END;
    BEGIN
        INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
            expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
        VALUES('B.ETFIQ.SPY.001',t+interval '1 minute',991002,t+interval '1 minute',t+interval '10 minutes',
            'DIRECT_ETFIQ_PAGE','PAGE',
            'AUTO-ETFIQ-'||to_char((t+interval '1 minute') AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI'),s||s);
        RAISE EXCEPTION 'G2_SCOPE_DUPLICATE';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_EXECUTION_SCOPE_INVALID' THEN RAISE; END IF;
    END;
    IF NOT EXISTS(SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE execution_id=e AND state='SUCCEEDED' AND result_ref=c)
        OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1)<>baseline+1
        OR has_function_privilege('service_role',
            'investment_os_internal.br_control_guard_etfiq_scope_v1()','EXECUTE')
    THEN RAISE EXCEPTION 'G2_TERMINAL_GUARD_PARITY'; END IF;
    DELETE FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=e;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=e;
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id IN(c,wrong,raw);
    RAISE NOTICE 'PASS: terminal event/capture identity, source and page rejection, scope, ACL and cleanup';
END;
$test$;
