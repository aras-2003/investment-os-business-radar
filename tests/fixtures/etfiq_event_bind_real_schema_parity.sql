-- Synthetic source-local binding regression, isolated TEST only.
-- Uses exact admitted v7 capture, v4 execution, retrieval event and terminal guard.
DO $test$
DECLARE
    t timestamptz := '2024-01-15 18:00:00+00';
    url text := 'https://etfiq.com/markets/sectors/';
    rows jsonb;
    targets jsonb;
    env jsonb;
    body_bytes bytea;
    scope jsonb;
    before_count bigint;
    terminal_at timestamptz;
    eid uuid;
    cid uuid;
    result jsonb;
    mode text;
    expected_exact int;
    x record;
BEGIN
    SELECT count(*) INTO before_count FROM investment_os_internal.br_bronze_capture_v1;
    SELECT jsonb_agg(jsonb_build_object(
        'code','DR_EQ_SECTOR_'||sector||'_'||period,
        'date',CASE WHEN period LIKE 'FLOW%' THEN '2024-01-11' ELSE '2024-01-12' END,
        'value',2.5,'source_url',url,
        'release_reference','ETFIQ '||CASE WHEN period LIKE 'FLOW%' THEN '2024-01-11' ELSE '2024-01-12' END,
        'window_start',CASE period WHEN 'TR1W' THEN '2024-01-05'
            WHEN 'TR1M' THEN '2023-12-12' WHEN 'TR3M' THEN '2023-10-12'
            WHEN 'FLOW1M' THEN '2023-12-11' ELSE '2023-10-11' END
    ) || CASE WHEN period LIKE 'FLOW%' THEN jsonb_build_object(
        'capture_method','automated_etfiq_flow_display_v1','flow_as_of','2024-01-11',
        'price_page_date','2024-01-12','window_basis','PUBLISHER_PAGE_WINDOW_NOT_FUND_DENOMINATOR',
        'methodology_url','https://etfiq.com/methodology/flows','flow_source_variant','hub',
        'funds_with_flow',4,'sector_fund_count',6)
        ELSE jsonb_build_object('capture_method','automated_etfiq_display_metric_v1','fund_count',4) END
        ORDER BY sector,period) INTO rows
    FROM unnest(ARRAY['COMMUNICATIONS','CONSUMER_CYCLICAL','CONSUMER_DEFENSIVE',
        'ENERGY','FINANCIALS','HEALTH_CARE','INDUSTRIALS','MATERIALS','REAL_ESTATE',
        'TECHNOLOGY','UTILITIES']) sector
    CROSS JOIN unnest(ARRAY['TR1W','TR1M','TR3M','FLOW1M','FLOW3M']) period;
    SELECT jsonb_agg(jsonb_build_object(
        'occurrence_id',ord,'indicator_code',j->>'code','source_date',j->>'date',
        'expected_dates',jsonb_build_array(j->>'date'),'source_group','ETFIQ_COMPUTED',
        'source_provider','ETFIQ computed metrics','status','DUE','next_check_at',t-interval '1 hour'
    ) ORDER BY ord) INTO targets FROM jsonb_array_elements(rows) WITH ORDINALITY a(j,ord);
    FOR x IN SELECT * FROM (VALUES
        (101,'DR_EQ_SECTOR_ENERGY_TR1W','2024-01-10'),
        (102,'DR_EQ_SECTOR_ENERGY_TR1W','2024-01-15'),
        (103,'DR_EQ_SECTOR_ENERGY_FLOW1M','2024-01-10'),
        (104,'DR_EQ_SECTOR_ENERGY_FLOW1M','2024-01-15')
    ) v(id,code,day) LOOP
        targets:=targets||jsonb_build_array(jsonb_build_object(
            'occurrence_id',x.id,'indicator_code',x.code,'source_date',x.day,
            'expected_dates',jsonb_build_array(x.day),'source_group','ETFIQ_COMPUTED',
            'source_provider','ETFIQ computed metrics','status','RETRY_DUE','next_check_at',t-interval '1 hour'));
    END LOOP;
    SELECT jsonb_agg(jsonb_build_object('occurrence_id',j->'occurrence_id',
        'indicator_code',j->'indicator_code','source_date',j->'source_date')
        ORDER BY (j->>'occurrence_id')::bigint) INTO scope FROM jsonb_array_elements(targets) j;
    FOREACH mode IN ARRAY ARRAY['FULL','PRICE_ONLY','FLOW_ONLY'] LOOP
        t:=t+interval '1 minute';
        expected_exact:=CASE mode WHEN 'FULL' THEN 55 WHEN 'PRICE_ONLY' THEN 33 ELSE 22 END;
        SELECT investment_os_internal.br_bronze_etfiq_computed_capture_v1(url,repeat('a',64),jsonb_agg(j))
        INTO env FROM jsonb_array_elements(rows) j
        WHERE mode='FULL' OR (mode='PRICE_ONLY' AND j->>'code' NOT LIKE '%FLOW%')
            OR (mode='FLOW_ONLY' AND j->>'code' LIKE '%FLOW%');
        body_bytes:=convert_to((env-ARRAY['response_sha256','response_hash_basis'])::text,'UTF8');
        eid:=gen_random_uuid(); cid:=gen_random_uuid();
        INSERT INTO investment_os_internal.br_bronze_capture_v1(
            capture_id,source_profile,source_url,retrieved_at,recorded_at,media_type,parser_version,body)
        VALUES(cid,'ETFIQ_COMPUTED_PAGE_V1',url,t,t,'application/vnd.br.etfiq-computed+json','1.0.0',
            body_bytes);
        INSERT INTO investment_os_internal.br_control_execution_v1(
            execution_id,process_id,slot_at,request_id,transport_kind,response_role,
            requested_at,expires_at,etfiq_dispatch_key,etfiq_scope)
        VALUES(eid,'B.ETFIQ.SECTOR.001',t,995100+expected_exact,'DIRECT_ETFIQ_PAGE','PAGE',
            t,t+interval '10 minutes','AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI'),
            scope);
        INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1(
            execution_id,capture_id,control_request_id,response_sha256,response_hash_basis,retrieved_at,recorded_at)
        VALUES(eid,cid,995100+expected_exact,repeat('a',64),'DECODED_HTTP_TEXT_UTF8',t,t);
        result:=investment_os_internal.br_silver_etfiq_bind_event_v1(eid,t,targets);
        IF jsonb_array_length(result)<>55
            OR (SELECT count(*) FROM jsonb_array_elements(result) j WHERE j->>'status'='EXACT_VINTAGE')<>expected_exact
            OR (SELECT count(*) FROM jsonb_array_elements(result) j WHERE
                j->>'status'='INVALID_SCHEMA')<>55-expected_exact
            OR EXISTS(SELECT 1 FROM jsonb_array_elements(result) j WHERE j->>'status'='INVALID_SCHEMA'
                AND (j->'projection' IS DISTINCT FROM 'null'::jsonb OR j->'observed_date' IS DISTINCT FROM
                    'null'::jsonb))
            OR EXISTS(SELECT 1 FROM jsonb_array_elements(result) j WHERE j#>>'{lineage,capture_id}' IS DISTINCT FROM
                cid::text)
            OR (SELECT j->>'expected_date' FROM jsonb_array_elements(result) j WHERE
                j->>'indicator_code'='DR_EQ_SECTOR_ENERGY_TR1W')
                IS DISTINCT FROM (CASE WHEN mode='FLOW_ONLY' THEN '2024-01-15' ELSE '2024-01-12' END)
            OR (SELECT j->>'expected_date' FROM jsonb_array_elements(result) j WHERE
                j->>'indicator_code'='DR_EQ_SECTOR_ENERGY_FLOW1M')
                IS DISTINCT FROM (CASE WHEN mode='PRICE_ONLY' THEN '2024-01-15' ELSE '2024-01-11' END)
            OR EXISTS(SELECT 1 FROM jsonb_array_elements(result) j WHERE j->>'occurrence_id' IN ('101','103'))
        THEN RAISE EXCEPTION 'ETFIQ_FAMILY_VINTAGE_PARITY %',mode; END IF;
        IF result IS DISTINCT FROM investment_os_internal.br_silver_etfiq_bind_event_v1(eid,t,
            (SELECT jsonb_agg(j ORDER BY ord DESC) FROM jsonb_array_elements(targets) WITH ORDINALITY a(j,ord)))
        THEN RAISE EXCEPTION 'ETFIQ_FAMILY_VINTAGE_ORDER %',mode; END IF;
        IF EXISTS(SELECT 1 FROM jsonb_array_elements(result) j
            WHERE j#>>'{lineage,request_id}' IS DISTINCT FROM (995100+expected_exact)::text
                OR j#>>'{lineage,response_sha256}' IS DISTINCT FROM repeat('a',64))
        THEN RAISE EXCEPTION 'ETFIQ_EVENT_LINEAGE'; END IF;
        BEGIN
            PERFORM investment_os_internal.br_silver_etfiq_bind_event_v1(eid,t-interval '1 microsecond',targets);
            RAISE EXCEPTION 'ETFIQ_FUTURE_EVENT_ACCEPTED';
        EXCEPTION WHEN no_data_found THEN NULL; END;
        terminal_at:=t+interval '1 second';
        UPDATE investment_os_internal.br_control_execution_v1
        SET state='SUCCEEDED',finished_at=terminal_at,result_ref=cid WHERE execution_id=eid;
        BEGIN
            PERFORM investment_os_internal.br_silver_etfiq_bind_event_v1(eid,t,targets);
            RAISE EXCEPTION 'ETFIQ_FUTURE_TERMINAL_ACCEPTED';
        EXCEPTION WHEN no_data_found THEN NULL; END;
        IF result IS DISTINCT FROM investment_os_internal.br_silver_etfiq_bind_event_v1(eid,terminal_at,targets)
        THEN RAISE EXCEPTION 'ETFIQ_TERMINAL_REPLAY'; END IF;
        DELETE FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=eid;
        DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=eid;
        DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=cid;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>before_count
        OR has_function_privilege('service_role',
            'investment_os_internal.br_silver_etfiq_bind_event_v1(uuid,timestamptz,jsonb)','EXECUTE')
        OR has_function_privilege('anon',
            'investment_os_internal.br_silver_etfiq_bind_event_v1(uuid,timestamptz,jsonb)','EXECUTE')
        OR has_function_privilege('authenticated',
            'investment_os_internal.br_silver_etfiq_bind_event_v1(uuid,timestamptz,jsonb)','EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_EVENT_CLEANUP_ACL'; END IF;
END;
$test$;
