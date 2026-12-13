-- TEST-only scope DDL parity, preserve v3 transports and reject unknown pages.
DO $test$
DECLARE
    t timestamptz:=date_trunc('minute',clock_timestamp())-interval '2 minutes';
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    baseline int;
    s jsonb:='[{"occurrence_id":15,"indicator_code":"DR_EQ_SPY_MA200_DISTANCE","source_date":"2024-01-12"}]';
BEGIN
    SELECT count(*) INTO baseline FROM investment_os_internal.br_control_execution_v1;
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,
        requested_at,expires_at,claim_sha256)
    VALUES('B.TEST.EDGE.001',t,991101,t,t+interval '10 minutes',repeat('1',64));
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,secondary_request_id,secondary_response_role,
        expected_date,occurrence_id)
    VALUES('B.TEST.PAIR.001',t,991102,t,t+interval '10 minutes','DIRECT_PAIR','API',
        991103,'HTML','2024-01-12',901);
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,expected_date,occurrence_ids,expected_period,release_reference)
    VALUES('B.BLS.CAPTURE.001',t,991104,t,t+interval '10 minutes','DIRECT_SINGLE','API',
        '2024-02-02',ARRAY[902,903,904]::bigint[],'2024-01-31','BLS synthetic');
    INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
        expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
    VALUES('B.ETFIQ.SPY.001',t,991105,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,s);
    BEGIN
        INSERT INTO investment_os_internal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,
            expires_at,transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
        VALUES('B.TEST.UNKNOWN.001',t,991106,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,s);
        RAISE EXCEPTION 'ETFIQ_SCHEMA_UNKNOWN_ROUTE';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    IF (SELECT count(*) FROM investment_os_internal.br_control_execution_v1)<>baseline+4
    THEN RAISE EXCEPTION 'ETFIQ_SCHEMA_PARITY'; END IF;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE request_id BETWEEN 991101 AND 991105;
END;
$test$;
