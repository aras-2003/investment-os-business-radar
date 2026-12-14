-- Exact synthetic fixture; positive and negative cases fail closed.
DO $test$
DECLARE
    t timestamptz:=TIMESTAMPTZ '2026-12-14 09:00:00+00';
    url text:='https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/master.20261211.idx';
    bytes bytea:=convert_to(repeat('x',1000),'UTF8');
    ex1 uuid; ex2 uuid; other uuid; cap uuid; sha text; old_cap uuid; bad_cap uuid; bad_sha text;
    r record; neg int:=0;
BEGIN
    INSERT INTO p03_pkg_rehearsal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,expires_at,
        transport_kind,response_role,expected_date,sec_attempt_no)
    VALUES('B.SEC.CAPTURE.001',t,101,t,t+interval '10 minutes','DIRECT_SEC_INDEX','INDEX','2026-12-11',1)
    RETURNING execution_id INTO ex1;
    INSERT INTO p03_pkg_rehearsal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,expires_at,
        transport_kind,response_role,expected_date,sec_attempt_no)
    VALUES('B.SEC.CAPTURE.001',t+interval '1 minute',102,t+interval '1 minute',t+interval '11 minutes',
        'DIRECT_SEC_INDEX','INDEX','2026-12-11',2) RETURNING execution_id INTO ex2;
    INSERT INTO p03_pkg_rehearsal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,expires_at,
        transport_kind,response_role,expected_date,occurrence_ids,expected_period,release_reference)
    VALUES('B.BLS.CAPTURE.001',t,900,t,t+interval '10 minutes','DIRECT_SINGLE','API','2026-12-14',
        ARRAY[1,2,3]::bigint[],'2026-11-30','SYNTHETIC') RETURNING execution_id INTO other;
    FOR r IN SELECT * FROM (VALUES
        (103,DATE '2026-12-11',1,'DIRECT_SEC_INDEX','INDEX','B.SEC.CAPTURE.001',10),
        (104,DATE '2026-12-11',NULL,'DIRECT_SEC_INDEX','INDEX','B.SEC.CAPTURE.001',10),
        (105,DATE '2026-12-11',4,'DIRECT_SEC_INDEX','INDEX','B.SEC.CAPTURE.001',10),
        (106,DATE '2026-12-12',1,'DIRECT_SEC_INDEX','INDEX','B.SEC.CAPTURE.001',10),
        (107,DATE '2026-12-14',1,'DIRECT_SEC_INDEX','INDEX','B.SEC.CAPTURE.001',10),
        (108,DATE '2026-12-04',1,'DIRECT_SEC_INDEX','INDEX','B.SEC.CAPTURE.001',10),
        (109,DATE '2026-12-11',3,'DIRECT_SEC_INDEX','API','B.SEC.CAPTURE.001',10),
        (110,DATE '2026-12-11',3,'DIRECT_SEC_INDEX','INDEX','B.BLS.CAPTURE.001',10),
        (111,DATE '2026-12-11',3,'DIRECT_SINGLE','INDEX','B.SEC.CAPTURE.001',10),
        (112,DATE '2026-12-11',3,'DIRECT_SEC_INDEX','INDEX','B.SEC.CAPTURE.001',15),
        (900,DATE '2026-12-11',3,'DIRECT_SEC_INDEX','INDEX','B.SEC.CAPTURE.001',10)
    ) v(id,dt,attempt,transport,role,process,minutes) LOOP
        BEGIN
            INSERT INTO p03_pkg_rehearsal.br_control_execution_v1(process_id,slot_at,request_id,
                requested_at,expires_at,transport_kind,response_role,expected_date,sec_attempt_no)
            VALUES(r.process,t+r.id*interval '1 second',r.id,t+r.id*interval '1 second',
                t+r.id*interval '1 second'+r.minutes*interval '1 minute',r.transport,r.role,r.dt,r.attempt);
            RAISE EXCEPTION USING ERRCODE='P0301',MESSAGE='Invalid execution accepted';
        EXCEPTION WHEN check_violation OR unique_violation OR exclusion_violation THEN neg:=neg+1; END;
    END LOOP;
    INSERT INTO p03_pkg_rehearsal.br_bronze_capture_v1(source_profile,source_url,retrieved_at,
        recorded_at,media_type,parser_version,body)
    VALUES('SEC_DAILY_INDEX_TEXT_V1',url,t+interval '2 seconds',t+interval '3 seconds','text/plain','1.0.0',bytes)
    RETURNING capture_id,body_sha256 INTO cap,sha;
    INSERT INTO p03_pkg_rehearsal.br_bronze_capture_v1(source_profile,source_url,retrieved_at,
        recorded_at,media_type,parser_version,body)
    VALUES('SEC_DAILY_INDEX_TEXT_V1',url,t+interval '62 seconds',t+interval '63 seconds','text/plain','1.0.0',bytes)
    ON CONFLICT(source_profile,body_sha256) DO NOTHING;
    INSERT INTO p03_pkg_rehearsal.br_bronze_capture_v1(source_profile,source_url,retrieved_at,
        recorded_at,media_type,parser_version,body)
    VALUES('SEC_DAILY_INDEX_TEXT_V1',replace(url,'20261211','20261210'),t+interval '2 seconds',
        t+interval '3 seconds','text/plain','1.0.0',convert_to(repeat('y',1000),'UTF8'))
    RETURNING capture_id,body_sha256 INTO bad_cap,bad_sha;
    INSERT INTO p03_pkg_rehearsal.br_bronze_capture_v1(source_profile,source_url,retrieved_at,
        recorded_at,media_type,parser_version,body)
    VALUES('US_TREASURY_STATIC','https://home.treasury.gov/sites/default/files/interest-rates/yield.xml',
        t,t,'text/xml','1.0.0',convert_to('<synthetic/>','UTF8')) RETURNING capture_id INTO old_cap;
    FOR r IN SELECT * FROM (VALUES
        (ex1,102::bigint,cap,sha,'DECODED_HTTP_TEXT_UTF8',t+interval '2 seconds'),
        (ex1,101,cap,repeat('0',64),'DECODED_HTTP_TEXT_UTF8',t+interval '2 seconds'),
        (ex1,101,cap,sha,'ORIGINAL_HTTP_BYTES',t+interval '2 seconds'),
        (ex1,101,bad_cap,bad_sha,'DECODED_HTTP_TEXT_UTF8',t+interval '2 seconds'),
        (ex1,101,cap,sha,'DECODED_HTTP_TEXT_UTF8',t-interval '1 second'),
        (other,900,cap,sha,'DECODED_HTTP_TEXT_UTF8',t+interval '2 seconds')
    ) v(eid,rid,cid,digest,basis,received) LOOP
        BEGIN
            INSERT INTO p03_pkg_rehearsal.br_bronze_retrieval_event_v1(execution_id,control_request_id,
                capture_id,response_sha256,response_hash_basis,retrieved_at,recorded_at)
            VALUES(r.eid,r.rid,r.cid,r.digest,r.basis,r.received,t+interval '3 seconds');
            RAISE EXCEPTION USING ERRCODE='P0301',MESSAGE='Invalid event accepted';
        EXCEPTION WHEN raise_exception THEN neg:=neg+1; END;
    END LOOP;
    BEGIN
        UPDATE p03_pkg_rehearsal.br_control_execution_v1 SET expected_date='2026-12-10' WHERE execution_id=ex1;
        RAISE EXCEPTION USING ERRCODE='P0301',MESSAGE='Identity mutation accepted';
    EXCEPTION WHEN raise_exception THEN neg:=neg+1; END;
    BEGIN
        UPDATE p03_pkg_rehearsal.br_control_execution_v1 SET state='SUCCEEDED',result_ref=cap,
            finished_at=t+interval '20 seconds' WHERE execution_id=ex1;
        RAISE EXCEPTION USING ERRCODE='P0301',MESSAGE='Terminal without event accepted';
    EXCEPTION WHEN raise_exception THEN neg:=neg+1; END;
    INSERT INTO p03_pkg_rehearsal.br_bronze_retrieval_event_v1(execution_id,control_request_id,capture_id,
        response_sha256,response_hash_basis,retrieved_at,recorded_at)
    VALUES(ex1,101,cap,sha,'DECODED_HTTP_TEXT_UTF8',t+interval '2 seconds',t+interval '3 seconds');
    BEGIN
        UPDATE p03_pkg_rehearsal.br_control_execution_v1 SET state='FAILED',reason='ADAPTER_REJECTED',
            finished_at=t+interval '20 seconds' WHERE execution_id=ex1;
        RAISE EXCEPTION USING ERRCODE='P0301',MESSAGE='Failure with event accepted';
    EXCEPTION WHEN raise_exception THEN neg:=neg+1; END;
    UPDATE p03_pkg_rehearsal.br_control_execution_v1 SET state='SUCCEEDED',result_ref=cap,
        finished_at=t+interval '20 seconds' WHERE execution_id=ex1;
    INSERT INTO p03_pkg_rehearsal.br_bronze_retrieval_event_v1(execution_id,control_request_id,capture_id,
        response_sha256,response_hash_basis,retrieved_at,recorded_at)
    VALUES(ex2,102,cap,sha,'DECODED_HTTP_TEXT_UTF8',t+interval '62 seconds',t+interval '63 seconds');
    UPDATE p03_pkg_rehearsal.br_control_execution_v1 SET state='SUCCEEDED',result_ref=cap,
        finished_at=t+interval '80 seconds' WHERE execution_id=ex2;
    BEGIN
        UPDATE p03_pkg_rehearsal.br_control_execution_v1 SET state='FAILED',result_ref=NULL,
            reason='ADAPTER_REJECTED' WHERE execution_id=ex1;
        RAISE EXCEPTION USING ERRCODE='P0301',MESSAGE='Terminal mutation accepted';
    EXCEPTION WHEN raise_exception THEN neg:=neg+1; END;
    BEGIN
        DELETE FROM p03_pkg_rehearsal.br_control_execution_v1 WHERE execution_id=ex1;
        RAISE EXCEPTION USING ERRCODE='P0301',MESSAGE='Execution deletion accepted';
    EXCEPTION WHEN raise_exception THEN neg:=neg+1; END;
    BEGIN
        UPDATE p03_pkg_rehearsal.br_bronze_retrieval_event_v1 SET response_sha256=repeat('0',64) WHERE execution_id=ex1;
        RAISE EXCEPTION USING ERRCODE='P0301',MESSAGE='Event update accepted';
    EXCEPTION WHEN raise_exception THEN neg:=neg+1; END;
    BEGIN
        DELETE FROM p03_pkg_rehearsal.br_bronze_retrieval_event_v1 WHERE execution_id=ex1;
        RAISE EXCEPTION USING ERRCODE='P0301',MESSAGE='Event deletion accepted';
    EXCEPTION WHEN raise_exception THEN neg:=neg+1; END;
    BEGIN
        UPDATE p03_pkg_rehearsal.br_bronze_capture_v1 SET body=convert_to(repeat('z',1000),'UTF8') WHERE capture_id=cap;
        RAISE EXCEPTION USING ERRCODE='P0301',MESSAGE='Capture mutation accepted';
    EXCEPTION WHEN raise_exception THEN neg:=neg+1; END;
    BEGIN
        DELETE FROM p03_pkg_rehearsal.br_bronze_capture_v1 WHERE capture_id=bad_cap;
        RAISE EXCEPTION USING ERRCODE='P0301',MESSAGE='Capture deletion accepted';
    EXCEPTION WHEN raise_exception THEN neg:=neg+1; END;
    UPDATE p03_pkg_rehearsal.br_bronze_capture_v1 SET body=convert_to('<synthetic2/>','UTF8') WHERE capture_id=old_cap;
    IF neg<>26 OR (SELECT count(*) FROM p03_pkg_rehearsal.br_bronze_retrieval_event_v1)<>2
       OR (SELECT count(*) FROM p03_pkg_rehearsal.br_bronze_capture_v1 WHERE body_sha256=sha
           AND source_profile='SEC_DAILY_INDEX_TEXT_V1')<>1
       OR (SELECT count(*) FROM p03_pkg_rehearsal.br_control_execution_v1 WHERE state='SUCCEEDED')<>2
       OR NOT EXISTS(SELECT 1 FROM p03_pkg_rehearsal.br_bronze_capture_v1 WHERE capture_id=old_cap
           AND body=convert_to('<synthetic2/>','UTF8')) THEN
        RAISE EXCEPTION 'Consolidated scope/lineage mismatch: %',neg;
    END IF;
    RAISE NOTICE 'PASS: 26 negative checks, 2 executions/2 events/1 matching SEC capture';
END $test$;
