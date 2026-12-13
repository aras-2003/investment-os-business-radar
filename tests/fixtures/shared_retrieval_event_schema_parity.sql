-- Schema-only synthetic probe. No transport authority, publication or actual provider request.
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '1 minute';
    cap uuid;
    e1 uuid;
    e2 uuid;
    e3 uuid;
    req bigint:=900000001;
    prior_count int;
    prior_executions int;
    prior_captures int;
    c record;
    rejected boolean;
    n int:=0;
BEGIN
    SELECT count(*) INTO prior_count FROM investment_os_internal.br_bronze_retrieval_event_v1;
    SELECT count(*) INTO prior_executions FROM investment_os_internal.br_control_execution_v1;
    SELECT count(*) INTO prior_captures FROM investment_os_internal.br_bronze_capture_v1;
    INSERT INTO investment_os_internal.br_bronze_capture_v1(
        source_profile,source_url,retrieved_at,media_type,parser_version,body)
    VALUES('US_TREASURY_STATIC','https://home.treasury.gov/sites/default/files/interest-rates/yield.xml',
        t,'application/xml','1.0.0',convert_to('synthetic event schema fixture','UTF8'))
    RETURNING capture_id INTO cap;
    INSERT INTO investment_os_internal.br_control_execution_v1(
        process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES('B.TEST.EVENT.001',t,req,repeat('a',64),t,t+interval '10 minutes') RETURNING execution_id INTO e1;
    INSERT INTO investment_os_internal.br_control_execution_v1(
        process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES('B.TEST.EVENT.002',t,req+1,repeat('b',64),t,t+interval '10 minutes') RETURNING execution_id INTO e2;
    INSERT INTO investment_os_internal.br_control_execution_v1(
        process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES('B.TEST.EVENT.003',t,req+2,repeat('c',64),t,t+interval '10 minutes') RETURNING execution_id INTO e3;
    INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1
        (execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,retrieved_at)
    VALUES(e1,req,cap,repeat('d',64),'ORIGINAL_HTTP_BYTES',t),
        (e2,req+1,cap,repeat('e',64),'DECODED_HTTP_TEXT_UTF8',t+interval '1 second');
    FOR c IN SELECT * FROM (VALUES
        (e1,req+2,cap,repeat('d',64),'ORIGINAL_HTTP_BYTES',t,t),
        (e3,req,cap,repeat('d',64),'ORIGINAL_HTTP_BYTES',t,t),
        (gen_random_uuid(),req+2,cap,repeat('d',64),'ORIGINAL_HTTP_BYTES',t,t),
        (e3,req+2,gen_random_uuid(),repeat('d',64),'ORIGINAL_HTTP_BYTES',t,t),
        (e3,req+2,cap,'invalid','ORIGINAL_HTTP_BYTES',t,t),
        (e3,req+2,cap,repeat('d',64),'UNKNOWN',t,t),
        (e3,req+2,cap,repeat('d',64),'ORIGINAL_HTTP_BYTES',t+interval '1 second',t),
        (e3,req+2,cap,repeat('d',64),'ORIGINAL_HTTP_BYTES','-infinity'::timestamptz,t),
        (e3,req+2,cap,repeat('d',64),'ORIGINAL_HTTP_BYTES',t,'infinity'::timestamptz),
        (e3,0::bigint,cap,repeat('d',64),'ORIGINAL_HTTP_BYTES',t,t)
    ) x(eid,request_id,cid,digest,basis,retrieved,recorded) LOOP
        rejected:=false;
        BEGIN
            INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1
                (execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,
                    retrieved_at,recorded_at)
            VALUES(c.eid,c.request_id,c.cid,c.digest,c.basis,c.retrieved,c.recorded);
        EXCEPTION WHEN unique_violation OR foreign_key_violation OR check_violation THEN rejected:=true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'EVENT_SCHEMA_NEGATIVE_ACCEPTED'; END IF;
        n:=n+1;
    END LOOP;
    IF n<>10 OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>prior_count+2
        OR (SELECT count(DISTINCT capture_id) FROM investment_os_internal.br_bronze_retrieval_event_v1
            WHERE execution_id IN (e1,e2))<>1
        OR NOT (SELECT relrowsecurity FROM pg_class
            WHERE oid='investment_os_internal.br_bronze_retrieval_event_v1'::regclass)
        OR EXISTS(SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
            AND (has_table_privilege(oid,'investment_os_internal.br_bronze_retrieval_event_v1',
                'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                OR has_any_column_privilege(oid,'investment_os_internal.br_bronze_retrieval_event_v1',
                    'SELECT,INSERT,UPDATE,REFERENCES')))
    THEN RAISE EXCEPTION 'EVENT_SCHEMA_PARITY'; END IF;
    DELETE FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id IN (e1,e2);
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id IN (e1,e2,e3);
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=cap;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>prior_count
        OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1)<>prior_executions
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>prior_captures
    THEN RAISE EXCEPTION 'EVENT_SCHEMA_CLEANUP'; END IF;
    RAISE NOTICE 'PASS: two events one capture, ten constraint rejections and ACL';
END;
$test$;
