-- Synthetic exact v3→v4 execution and event-link rehearsal, no HTTP or real queue.
DO $test$
DECLARE
    t timestamptz:=date_trunc('minute',clock_timestamp())-interval '2 minutes';
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    prior_count int;
    e uuid;
    c uuid;
    spy1 uuid;
    spy2 uuid;
    other_page uuid;
    unbound uuid;
    cap jsonb;
    replay jsonb;
    s jsonb;
    r record;
    n int:=0;
    rejected boolean;
    rows jsonb:='[{"code":"DR_EQ_SPY_MA200_DISTANCE","date":"2024-01-12","value":2.5,
        "source_url":"https://etfiq.com/funds/spy/technical/","release_reference":"ETFIQ 2024-01-12",
        "price_basis":"DISTRIBUTION_ADJUSTED","capture_method":"automated_etfiq_display_metric_v1"}]';
BEGIN
    SELECT count(*) INTO prior_count FROM investment_os_internal.br_control_execution_v1;
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,
        requested_at,expires_at,claim_sha256)
    VALUES('B.TEST.EDGE.001',t,900100001,t,t+interval '10 minutes',repeat('1',64));
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,secondary_request_id,secondary_response_role,
        expected_date,occurrence_id)
    VALUES('B.TEST.PAIR.001',t,900100002,t,t+interval '10 minutes','DIRECT_PAIR','API',
        900100003,'HTML','2024-01-12',901);
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,expected_date,occurrence_ids,expected_period,release_reference)
    VALUES('B.BLS.CAPTURE.001',t,900100004,t,t+interval '10 minutes','DIRECT_SINGLE','API',
        '2024-02-02',ARRAY[902,903,904]::bigint[],'2024-01-31','BLS synthetic');
    FOR r IN SELECT * FROM (VALUES
        ('B.ETFIQ.SECTOR.001',900100010::bigint,
            '[{"occurrence_id":11,"indicator_code":"DR_EQ_SECTOR_ENERGY_TR1W","source_date":"2024-01-12"},
            {"occurrence_id":12,"indicator_code":"DR_EQ_SECTOR_ENERGY_FLOW1M","source_date":"2024-01-11"}]'::jsonb),
        ('B.ETFIQ.VOO.001',900100011::bigint,
            '[{"occurrence_id":13,"indicator_code":"DR_EQ_VOO_TR1W","source_date":"2024-01-12"}]'::jsonb),
        ('B.ETFIQ.RSP_IVV.001',900100012::bigint,
            '[{"occurrence_id":14,"indicator_code":"DR_EQ_IVV_TR3M","source_date":"2024-01-12"}]'::jsonb),
        ('B.ETFIQ.SPY.001',900100013::bigint,
            '[{"occurrence_id":15,"indicator_code":"DR_EQ_SPY_MA200_DISTANCE","source_date":"2024-01-12"}]'::jsonb)
    ) x(pid,req,scope) LOOP
        INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,
            requested_at,expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
        VALUES(r.pid,t,r.req,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,r.scope)
        RETURNING execution_id INTO e;
        IF r.pid='B.ETFIQ.SPY.001' THEN spy1:=e; s:=r.scope; END IF;
        IF r.pid='B.ETFIQ.VOO.001' THEN other_page:=e; END IF;
        IF r.pid='B.ETFIQ.RSP_IVV.001' THEN unbound:=e; END IF;
    END LOOP;
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
    VALUES('B.ETFIQ.SPY.001',t+interval '1 minute',900100014,t+interval '1 minute',
        t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',
        'AUTO-ETFIQ-'||to_char((t+interval '1 minute') AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI'),s)
    RETURNING execution_id INTO spy2;
    FOR r IN SELECT * FROM (VALUES
        ('B.ETFIQ.SPY.001',900100003::bigint,s),
        ('B.ETFIQ.SPY.001',900100015::bigint,'[]'::jsonb),
        ('B.ETFIQ.SPY.001',900100015::bigint,s||s),
        ('B.ETFIQ.SPY.001',900100015::bigint,jsonb_set(s,'{0,indicator_code}','"DR_EQ_VOO_TR1W"')),
        ('B.ETFIQ.SPY.001',900100015::bigint,jsonb_set(s,'{0,source_date}','"2024-02-30"')),
        ('B.ETFIQ.SPY.001',900100015::bigint,jsonb_set(s,'{0,occurrence_id}','0')),
        ('B.TEST.UNKNOWN.001',900100015::bigint,s)
    ) x(pid,req,scope) LOOP
        rejected:=false;
        BEGIN
            INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,
                requested_at,expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
            VALUES(r.pid,t+interval '2 minutes',r.req,t+interval '2 minutes',t+interval '10 minutes',
                'DIRECT_ETFIQ_PAGE','PAGE',
                'AUTO-ETFIQ-'||to_char((t+interval '2 minutes') AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI'),
                    r.scope);
        EXCEPTION WHEN raise_exception OR check_violation OR unique_violation OR exclusion_violation
            OR data_exception THEN rejected:=true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'ETFIQ_SCOPE_NEGATIVE_ACCEPTED'; END IF;
        n:=n+1;
    END LOOP;
    BEGIN
        UPDATE investment_os_internal.br_control_execution_v1 SET etfiq_scope=jsonb_set(s,'{0,occurrence_id}','16')
        WHERE execution_id=spy1;
        RAISE EXCEPTION 'UNEXPECTED_MUTATION';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_EXECUTION_SCOPE_IMMUTABLE' THEN RAISE; END IF;
    END;
    cap:=investment_os_internal.br_bronze_etfiq_store_computed_v1(
        investment_os_internal.br_bronze_etfiq_computed_capture_v1(
            'https://etfiq.com/funds/spy/technical/',repeat('a',64),rows),t);
    c:=(cap->>'capture_id')::uuid;
    replay:=investment_os_internal.br_bronze_etfiq_store_computed_v1(
        investment_os_internal.br_bronze_etfiq_computed_capture_v1(
            'https://etfiq.com/funds/spy/technical/',repeat('b',64),rows),t+interval '1 minute');
    IF replay->>'capture_id' IS DISTINCT FROM c::text OR replay->>'inserted'<>'0'
        OR investment_os_internal.br_bronze_record_retrieval_event_v1(spy1,900100013,c,repeat('a',64),t)<>1
        OR investment_os_internal.br_bronze_record_retrieval_event_v1(spy2,900100014,c,repeat('b',64),t+interval
            '1 minute')<>1
        OR investment_os_internal.br_bronze_record_retrieval_event_v1(spy1,900100013,c,repeat('a',64),t)<>0
    THEN RAISE EXCEPTION 'ETFIQ_EXECUTION_EVENT_PARITY'; END IF;
    BEGIN
        PERFORM investment_os_internal.br_bronze_record_retrieval_event_v1(
            other_page,900100011,c,repeat('a',64),t);
        RAISE EXCEPTION 'UNEXPECTED_CROSS_PAGE_LINK';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'RETRIEVAL_EVENT_PROFILE' THEN RAISE; END IF;
    END;
    BEGIN
        UPDATE investment_os_internal.br_control_execution_v1
        SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=c WHERE execution_id=unbound;
        RAISE EXCEPTION 'UNEXPECTED_UNBOUND_SUCCESS';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_EXECUTION_TERMINAL_EVENT' THEN RAISE; END IF;
    END;
    BEGIN
        UPDATE investment_os_internal.br_control_execution_v1
        SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=gen_random_uuid()
        WHERE execution_id=spy1;
        RAISE EXCEPTION 'UNEXPECTED_WRONG_CAPTURE_SUCCESS';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_EXECUTION_TERMINAL_EVENT' THEN RAISE; END IF;
    END;
    BEGIN
        UPDATE investment_os_internal.br_control_execution_v1
        SET state='SUCCEEDED',finished_at=t,result_ref=c WHERE execution_id=spy1;
        RAISE EXCEPTION 'UNEXPECTED_EARLY_TERMINAL';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_EXECUTION_TERMINAL_EVENT' THEN RAISE; END IF;
    END;
    BEGIN
        UPDATE investment_os_internal.br_control_execution_v1
        SET state='FAILED',finished_at=clock_timestamp(),reason='ADAPTER_REJECTED' WHERE execution_id=spy2;
        RAISE EXCEPTION 'UNEXPECTED_FAILED_WITH_EVENT';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_EXECUTION_FAILURE_EVENT' THEN RAISE; END IF;
    END;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=c WHERE execution_id=spy1;
    IF investment_os_internal.br_bronze_record_retrieval_event_v1(spy1,900100013,c,repeat('a',64),t)<>0
    THEN RAISE EXCEPTION 'ETFIQ_EXECUTION_EVENT_TERMINAL_REPLAY'; END IF;
    BEGIN
        UPDATE investment_os_internal.br_control_execution_v1 SET result_ref=gen_random_uuid()
        WHERE execution_id=spy1;
        RAISE EXCEPTION 'UNEXPECTED_TERMINAL_MUTATION';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_EXECUTION_SCOPE_IMMUTABLE' THEN RAISE; END IF;
    END;
    BEGIN
        PERFORM investment_os_internal.br_bronze_record_retrieval_event_v1(spy1,900100013,c,repeat('c',64),t);
        RAISE EXCEPTION 'UNEXPECTED_EVENT_MUTATION';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'RETRIEVAL_EVENT_CONFLICT' THEN RAISE; END IF;
    END;
    IF n<>7 OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1)<>prior_count+8
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE capture_id=c)<>2
        OR NOT (SELECT relrowsecurity FROM pg_class
            WHERE oid='investment_os_internal.br_control_execution_v1'::regclass)
        OR has_function_privilege('service_role',
            'investment_os_internal.br_control_guard_etfiq_scope_v1()','EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_SCOPE_PARITY'; END IF;
    RAISE NOTICE
        'PASS: existing 3 transports, four page identities, two dates, twelve rejections, '
        'immutable scope, page binding and terminal event replay';
END;
$test$;
