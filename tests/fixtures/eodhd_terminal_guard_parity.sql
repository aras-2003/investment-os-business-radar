-- Synthetic exact guard regression in the disposable schema runner only.
DO $test$
DECLARE
    t timestamptz := ((clock_timestamp() AT TIME ZONE 'UTC')::date-2+time '12:00') AT TIME ZONE 'UTC';
    m record;
    e uuid;
    c uuid;
    req bigint := 993000;
    acq timestamptz := t+interval '2 seconds';
    original_at timestamptz := acq-interval '1 day';
    payload bytea;
    h text;
    baseline int;
    baseline_caps int;
    baseline_events int;
    ids uuid[] := '{}';
    captures uuid[] := '{}';
    suffix text := '?from='||to_char((original_at AT TIME ZONE 'UTC')::date-365,'YYYY-MM-DD')
        ||'&to='||to_char((original_at AT TIME ZONE 'UTC')::date-1,'YYYY-MM-DD')||'&period=d&order=a&fmt=json';
BEGIN
    SELECT count(*) INTO baseline FROM investment_os_internal.br_control_execution_v1;
    SELECT count(*) INTO baseline_caps FROM investment_os_internal.br_bronze_capture_v1;
    SELECT count(*) INTO baseline_events FROM investment_os_internal.br_bronze_retrieval_event_v1;
    -- Non-EODHD path must retain its pre-existing behavior.
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,requested_at,expires_at,claim_sha256)
    VALUES('B.TEST.EODHD_GUARD.001',t,req,t,t+interval '2 minutes',repeat('c',64))
    RETURNING execution_id INTO e;
    UPDATE investment_os_internal.br_control_execution_v1 SET slot_at=t-interval '1 day' WHERE execution_id=e;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=e;
    BEGIN
        INSERT INTO investment_os_internal.br_control_execution_v1
            (process_id,slot_at,request_id,requested_at,expires_at,claim_sha256)
        VALUES('B.EODHD.UNKNOWN.001',t,req,t,t+interval '2 minutes',repeat('c',64));
        RAISE EXCEPTION 'unknown route admitted';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM<>'EODHD_EXECUTION_SHAPE' THEN RAISE; END IF;
    END;
    FOR m IN SELECT * FROM (VALUES
        ('IUIT','IUIT.LSE'),('EMIM','EIMI.LSE'),('SWDA','IWDA.LSE'),('SMH','SMH.LSE'),
        ('WSML','WSML.LSE'),('XDWT','XDWT.LSE'),('CLD','CLD.WAR'),('DIG','DIG.WAR')
    ) v(ticker,symbol) LOOP
        req:=req+1;
        INSERT INTO investment_os_internal.br_control_execution_v1
            (process_id,slot_at,request_id,requested_at,expires_at,claim_sha256)
        VALUES('B.EODHD.'||m.ticker||'.001',t,req,t,t+interval '2 minutes',
            encode(sha256(convert_to('synthetic-guard-'||req,'UTF8')),'hex'))
        RETURNING execution_id INTO e;
        ids:=array_append(ids,e);
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1 SET slot_at=t-interval '1 minute'
            WHERE execution_id=e;
            RAISE EXCEPTION 'slot changed';
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'EODHD_EXECUTION_IMMUTABLE' THEN RAISE; END IF;
        END;
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1 SET process_id='B.TEST.EODHD_GUARD.001'
            WHERE execution_id=e;
            RAISE EXCEPTION 'route changed';
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'EODHD_EXECUTION_IMMUTABLE' THEN RAISE; END IF;
        END;
        UPDATE investment_os_internal.br_control_execution_v1 SET claimed_at=t+interval '1 second'
        WHERE execution_id=e;
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1 SET claimed_at=t+interval '2 seconds'
            WHERE execution_id=e;
            RAISE EXCEPTION 'claim changed';
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'EODHD_CLAIM_IMMUTABLE' THEN RAISE; END IF;
        END;
        payload:=convert_to(jsonb_build_object('synthetic_guard',m.symbol)::text,'UTF8');
        h:=encode(sha256(payload),'hex');
        INSERT INTO investment_os_internal.br_bronze_capture_v1
            (source_profile,source_url,retrieved_at,media_type,parser_version,body)
        VALUES('EODHD_CURRENT_EOD_V1','https://eodhd.com/api/eod/'||m.symbol||suffix,
            original_at,'application/json','1.0.0',payload) RETURNING capture_id INTO c;
        captures:=array_append(captures,c);
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1
            SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=c WHERE execution_id=e;
            RAISE EXCEPTION 'missing event accepted';
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'EODHD_TERMINAL_EVENT' THEN RAISE; END IF;
        END;
        INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1
            (execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,retrieved_at)
        VALUES(e,req,c,repeat('0',64),'ORIGINAL_HTTP_BYTES',acq);
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1
            SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=c WHERE execution_id=e;
            RAISE EXCEPTION 'wrong hash accepted';
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'EODHD_TERMINAL_EVENT' THEN RAISE; END IF;
        END;
        UPDATE investment_os_internal.br_bronze_retrieval_event_v1
        SET response_sha256=h,control_request_id=req+100 WHERE execution_id=e;
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1
            SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=c WHERE execution_id=e;
            RAISE EXCEPTION 'wrong request accepted';
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'EODHD_TERMINAL_EVENT' THEN RAISE; END IF;
        END;
        UPDATE investment_os_internal.br_bronze_retrieval_event_v1
        SET control_request_id=req,response_hash_basis='DECODED_HTTP_TEXT_UTF8' WHERE execution_id=e;
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1
            SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=c WHERE execution_id=e;
            RAISE EXCEPTION 'wrong hash basis accepted';
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'EODHD_TERMINAL_EVENT' THEN RAISE; END IF;
        END;
        UPDATE investment_os_internal.br_bronze_retrieval_event_v1
        SET response_hash_basis='ORIGINAL_HTTP_BYTES',retrieved_at=t WHERE execution_id=e;
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1
            SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=c WHERE execution_id=e;
            RAISE EXCEPTION 'preclaim event accepted';
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'EODHD_TERMINAL_EVENT' THEN RAISE; END IF;
        END;
        UPDATE investment_os_internal.br_bronze_retrieval_event_v1 SET retrieved_at=acq WHERE execution_id=e;
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1
            SET state='FAILED',finished_at=clock_timestamp(),reason='ADAPTER_REJECTED' WHERE execution_id=e;
            RAISE EXCEPTION 'failure with event accepted';
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'EODHD_FAILURE_EVENT' THEN RAISE; END IF;
        END;
        UPDATE investment_os_internal.br_control_execution_v1
        SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=c WHERE execution_id=e;
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1 SET finished_at=clock_timestamp()+interval '1 second'
            WHERE execution_id=e;
            RAISE EXCEPTION 'terminal rewrite accepted';
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'EODHD_EXECUTION_IMMUTABLE' THEN RAISE; END IF;
        END;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_control_execution_v1
        WHERE execution_id=ANY(ids) AND state='SUCCEEDED')<>8
        OR EXISTS(SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
            WHERE has_function_privilege(r,'investment_os_internal.br_control_guard_eodhd_v1()','EXECUTE'))
    THEN RAISE EXCEPTION 'EODHD guard positive or ACL'; END IF;
    -- Synthetic fixtures are cleaned; this is not a runtime deletion contract.
    DELETE FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=ANY(ids);
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=ANY(ids);
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=ANY(captures);
    IF (SELECT count(*) FROM investment_os_internal.br_control_execution_v1)<>baseline
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>baseline_caps
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>baseline_events
    THEN RAISE EXCEPTION 'EODHD guard fixture cleanup'; END IF;
END;
$test$;
