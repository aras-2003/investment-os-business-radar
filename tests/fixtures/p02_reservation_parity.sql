-- Synthetic dispatch insertion, no network calls. Actual execution schema and candidate guards.
DO $test$
DECLARE
    t timestamptz:=(((clock_timestamp() AT TIME ZONE 'Europe/Warsaw')::date-1)+time '08:00')
        AT TIME ZONE 'Europe/Warsaw';
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    d date:=(t AT TIME ZONE 'America/New_York')::date-2;
    ids bigint[]:=ARRAY[1,2,3,4,5]::bigint[];
    req jsonb:='[{"kind":"SECTOR","url":"https://etfiq.com/markets/sectors/","request_id":91001},
        {"kind":"VOO","url":"https://etfiq.com/markets/","request_id":91002},
        {"kind":"RSP","url":"https://etfiq.com/funds/rsp/technical/","request_id":91003},
        {"kind":"SPY","url":"https://etfiq.com/funds/spy/technical/","request_id":91004}]';
    s record;
    n int:=0;
    rejected boolean;
    prior int;
BEGIN
    -- Match the real log's separate slot uniqueness, including SMOKE.
    ALTER TABLE radar_runtime.etfiq_fetch_log ADD UNIQUE(slot_at);
    SELECT count(*) INTO prior FROM investment_os_internal.br_control_execution_v1;
    INSERT INTO public.market_indicators SELECT code,true FROM (VALUES
        ('DR_EQ_SECTOR_ENERGY_TR1W'),('DR_EQ_SECTOR_ENERGY_FLOW1M'),('DR_EQ_VOO_TR1W'),
        ('DR_EQ_IVV_TR3M'),('DR_EQ_SPY_MA200_DISTANCE')) x(code);
    INSERT INTO public.market_source_candidates
    SELECT code,'ETFIQ computed metrics','APPROVED',0,url FROM (VALUES
        ('DR_EQ_SECTOR_ENERGY_TR1W','https://etfiq.com/markets/sectors/'),
        ('DR_EQ_SECTOR_ENERGY_FLOW1M','https://etfiq.com/markets/sectors/'),
        ('DR_EQ_VOO_TR1W','https://etfiq.com/markets/'),
        ('DR_EQ_IVV_TR3M','https://etfiq.com/funds/rsp/technical/'),
        ('DR_EQ_SPY_MA200_DISTANCE','https://etfiq.com/funds/spy/technical/')) x(code,url);
    INSERT INTO public.decision_radar_source_occurrences
    SELECT id,code,day,'ETFIQ_COMPUTED','ETFIQ computed metrics',ARRAY[day],'ETFIQ '||day::text,
        'GLOBAL',t-interval '1 day',t-interval '1 hour',t-interval '1 hour'
    FROM (VALUES (1,'DR_EQ_SECTOR_ENERGY_TR1W',d),(2,'DR_EQ_SECTOR_ENERGY_FLOW1M',d-1),
        (3,'DR_EQ_VOO_TR1W',d),(4,'DR_EQ_IVV_TR3M',d),(5,'DR_EQ_SPY_MA200_DISTANCE',d)) x(id,code,day);
    INSERT INTO etfiq_queue SELECT unnest(ids),'DUE',t-interval '1 hour';
    -- Force a global request collision against a pre-existing pair.
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,secondary_request_id,secondary_response_role,
        expected_date,occurrence_id)
    VALUES('B.TEST.PAIR.001',t,91998,t,t+interval '10 minutes','DIRECT_PAIR','API',91999,'HTML',d,99);
    FOR s IN SELECT * FROM (VALUES
        (ids,req-3),
        (ids||ARRAY[5]::bigint[],req),
        (ids||ARRAY[999]::bigint[],req),
        (ids,jsonb_set(req,'{3,request_id}','91999')),
        (ids,jsonb_set(req,'{3,url}','"https://example.invalid/"')),
        (ids,jsonb_set(req,'{3,request_id}','91001'))
    ) x(scope,requests) LOOP
        rejected:=false;
        BEGIN
            INSERT INTO radar_runtime.etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,requests,due_ids)
            VALUES(k,'DUE','REQUESTED',t,t,s.requests,s.scope);
        EXCEPTION WHEN raise_exception OR check_violation OR unique_violation OR exclusion_violation
            OR data_exception THEN rejected:=true;
        END;
        IF NOT rejected OR (SELECT count(*) FROM radar_runtime.etfiq_fetch_log)<>0
            OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1)<>prior+1
        THEN RAISE EXCEPTION 'ETFIQ_DISPATCH_NEGATIVE_OR_ROLLBACK'; END IF;
        n:=n+1;
    END LOOP;
    UPDATE public.market_source_candidates SET automation_status='REVOKED'
    WHERE indicator_code='DR_EQ_SPY_MA200_DISTANCE';
    BEGIN
        INSERT INTO radar_runtime.etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,requests,due_ids)
        VALUES(k,'DUE','REQUESTED',t,t,req,ids);
        RAISE EXCEPTION 'UNEXPECTED_REVOKED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_DISPATCH_INCOMPLETE' THEN RAISE; END IF;
    END;
    UPDATE public.market_source_candidates SET automation_status='APPROVED';
    INSERT INTO radar_runtime.etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,requests,due_ids)
    VALUES(k,'DUE','REQUESTED',t,t,req,ids);
    IF (SELECT original_due_ids FROM radar_runtime.etfiq_fetch_log WHERE run_key=k) IS DISTINCT FROM ids
        OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
            WHERE etfiq_dispatch_key=k)<>4
        OR (SELECT sum(jsonb_array_length(etfiq_scope)) FROM investment_os_internal.br_control_execution_v1
            WHERE etfiq_dispatch_key=k)<>5
        OR (SELECT count(DISTINCT x->>'source_date') FROM investment_os_internal.br_control_execution_v1 e
            CROSS JOIN LATERAL jsonb_array_elements(e.etfiq_scope) x
            WHERE e.process_id='B.ETFIQ.SECTOR.001')<>2
    THEN RAISE EXCEPTION 'ETFIQ_DISPATCH_PARITY'; END IF;
    BEGIN
        INSERT INTO radar_runtime.etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,requests,due_ids)
        VALUES('AUTO-ETFIQ-'||to_char((t+interval '1 minute') AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI'),
            'DUE','REQUESTED',t+interval '1 minute',t+interval '1 minute',req,ids);
        RAISE EXCEPTION 'UNEXPECTED_DAILY_CAP';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_DISPATCH_CAP' THEN RAISE; END IF;
    END;
    INSERT INTO radar_runtime.etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,requests,due_ids)
    VALUES('SMOKE-SYNTHETIC','SMOKE','REQUESTED',t-interval '1 minute',t,req,'{}');
    IF n<>6 OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1)<>prior+5
        OR (SELECT original_due_ids FROM radar_runtime.etfiq_fetch_log WHERE mode='SMOKE') IS NOT NULL
        OR has_function_privilege('service_role',
            'investment_os_internal.br_control_reserve_etfiq_dispatch_v1()','EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_DISPATCH_FINAL'; END IF;
    RAISE NOTICE
        'PASS: four reserved pages, five original targets, eight negatives, rollback, daily '
        'cap and SMOKE unchanged';
END;
$test$;
