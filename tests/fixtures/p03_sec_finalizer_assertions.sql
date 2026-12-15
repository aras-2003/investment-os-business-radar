-- Fixed synthetic date fixture for December 2026 hosted experiment.
-- Re-running actual legacy writer outside its 30-day window requires date rebasing.
INSERT INTO p03_pkg_rehearsal.br_control_execution_v1(process_id,slot_at,request_id,requested_at,expires_at,
    transport_kind,response_role,expected_date,sec_attempt_no)
SELECT 'B.SEC.CAPTURE.001',t,id,t,t+interval '10 minutes','DIRECT_SEC_INDEX','INDEX',dt,attempt
FROM (SELECT id,dt,attempt,TIMESTAMPTZ '2026-12-14 09:00:00+00'+(id-101)*interval '1 minute' AS t
    FROM (VALUES(101,DATE '2026-12-11',1),(102,DATE '2026-12-11',2),(103,DATE '2026-12-10',1),
        (104,DATE '2026-12-09',1),(105,DATE '2026-12-08',1),(106,DATE '2026-12-07',1),
        (107,DATE '2026-12-10',2),(108,DATE '2026-12-09',2),(109,DATE '2026-12-08',2),
        (110,DATE '2026-12-07',2)) v(id,dt,attempt)) x;
INSERT INTO p03_pkg_rehearsal.sec_index_fetch_log(index_date,attempt_no,request_id,source_url,dispatched_at,status)
SELECT expected_date,sec_attempt_no,request_id,'https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/master.'
    ||to_char(expected_date,'YYYYMMDD')||'.idx',requested_at,'REQUESTED'
FROM p03_pkg_rehearsal.br_control_execution_v1;
INSERT INTO p03_pkg_rehearsal.sec_http_response
SELECT request_id,requested_at+interval '2 seconds',CASE WHEN request_id=107 THEN 403 ELSE 200 END,false,NULL,
    'Last Data Received: Dec '||extract(day FROM expected_date)::int||', 2026'||chr(10)
    ||repeat(' ',1000)||chr(10)||'CIK|Company Name|Form Type|Date Filed|File Name'||chr(10)
    ||'-----'||chr(10)||'1|Example One|10-K|'||to_char(expected_date,'YYYYMMDD')
    ||'|edgar/data/1/0000000001-26-000001.txt'||chr(10)
    ||'2|Example Two|10-K/A|'||to_char(expected_date,'YYYYMMDD')
    ||'|edgar/data/2/0000000001-26-000001.txt'||chr(10)
    ||'3|Outside Scope|8-K|'||to_char(expected_date,'YYYYMMDD')
    ||'|edgar/data/3/0000000003-26-000002.txt'||chr(10)
    ||CASE WHEN request_id=103 THEN 'invalid tail' ELSE '' END
FROM p03_pkg_rehearsal.br_control_execution_v1 WHERE request_id NOT IN (108,109);
DO $test$
DECLARE
    x uuid;
    got text;
    expected text;
    v record;
    used bigint;
BEGIN
    FOR v IN SELECT * FROM (VALUES (101,'FINALIZED'),(102,'FINALIZED'),
        (103,'ADAPTER_REJECTED'),(104,'AUTHORIZATION_REVOKED'),(105,'ADAPTER_REJECTED'),
        (106,'RETENTION_LIMIT'),(107,'RESPONSE_INVALID'),(108,'PENDING_HTTP'),(109,'RESPONSE_EXPIRED')) s(id,want)
    LOOP
        SELECT execution_id INTO STRICT x FROM p03_pkg_rehearsal.br_control_execution_v1 WHERE request_id=v.id;
        IF v.id=104 THEN UPDATE p03_pkg_rehearsal.sec_authority SET enabled=false WHERE singleton; END IF;
        IF v.id=105 THEN UPDATE p03_pkg_rehearsal.sec_authority SET enabled=true WHERE singleton; END IF;
        IF v.id=106 THEN
            SELECT sum(octet_length(body)) INTO used FROM p03_pkg_rehearsal.br_bronze_capture_v1
                WHERE source_profile='SEC_DAILY_INDEX_TEXT_V1';
            UPDATE p03_pkg_rehearsal.sec_authority SET logical_byte_cap=used WHERE singleton;
        END IF;
        SELECT p03_pkg_rehearsal.sec_finalize(x,requested_at+CASE WHEN v.id=109 THEN interval '10 minutes'
            ELSE interval '1 minute' END) INTO got
        FROM p03_pkg_rehearsal.br_control_execution_v1 WHERE execution_id=x;
        IF got IS DISTINCT FROM v.want THEN RAISE EXCEPTION 'Expected % for %, got %',v.want,v.id,got; END IF;
        IF v.id=101 THEN
            SELECT sum(octet_length(body)) INTO used FROM p03_pkg_rehearsal.br_bronze_capture_v1
                WHERE source_profile='SEC_DAILY_INDEX_TEXT_V1';
            UPDATE p03_pkg_rehearsal.sec_authority SET logical_byte_cap=used WHERE singleton;
        END IF;
        IF v.id=102 THEN UPDATE p03_pkg_rehearsal.sec_authority SET logical_byte_cap=1000000 WHERE singleton; END IF;
    END LOOP;
    SELECT execution_id INTO STRICT x FROM p03_pkg_rehearsal.br_control_execution_v1 WHERE request_id=101;
    IF p03_pkg_rehearsal.sec_finalize(x,TIMESTAMPTZ '2026-12-14 09:30:00+00')<>'ALREADY_TERMINAL' THEN
        RAISE EXCEPTION 'Replay failed';
    END IF;
    -- Deliberate corruption must be rejected; the subtransaction restores the original hash.
    BEGIN
        UPDATE p03_pkg_rehearsal.sec_index_fetch_log SET response_hash=repeat('0',32)
            WHERE request_id=101;
        PERFORM p03_pkg_rehearsal.sec_finalize(x,TIMESTAMPTZ '2026-12-14 09:30:00+00');
        RAISE EXCEPTION USING ERRCODE='P0302',MESSAGE='Corrupt terminal hash accepted';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM <> 'Terminal success readback mismatch' THEN RAISE; END IF;
    END;
    IF p03_pkg_rehearsal.sec_finalize(x,TIMESTAMPTZ '2026-12-14 09:30:00+00')<>'ALREADY_TERMINAL' THEN
        RAISE EXCEPTION 'Replay after corruption rollback failed';
    END IF;
    UPDATE p03_pkg_rehearsal.sec_index_fetch_log SET dispatched_at=dispatched_at+interval '1 second'
    WHERE request_id=110;
    SELECT execution_id INTO STRICT x FROM p03_pkg_rehearsal.br_control_execution_v1 WHERE request_id=110;
    BEGIN
        PERFORM p03_pkg_rehearsal.sec_finalize(x,TIMESTAMPTZ '2026-12-14 09:30:00+00');
        RAISE EXCEPTION USING ERRCODE='P0301',MESSAGE='Mismatched reservation accepted';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM <> 'Legacy reservation mismatch' THEN RAISE; END IF;
    END;
    IF NOT EXISTS (SELECT 1 FROM p03_pkg_rehearsal.br_control_execution_v1
        WHERE request_id=110 AND state='REQUESTED')
        OR NOT EXISTS (SELECT 1 FROM p03_pkg_rehearsal.sec_index_fetch_log
            WHERE request_id=110 AND status='REQUESTED') THEN
        RAISE EXCEPTION 'Rejected reservation changed terminal state';
    END IF;
    IF (SELECT count(*) FROM p03_pkg_rehearsal.br_bronze_capture_v1)<>1
        OR (SELECT count(*) FROM p03_pkg_rehearsal.br_bronze_retrieval_event_v1)<>2
        OR (SELECT count(*) FROM p03_pkg_rehearsal.sec_daily_index_checks)<>2
        OR (SELECT count(*) FROM p03_pkg_rehearsal.br_control_execution_v1 WHERE state='SUCCEEDED')<>2
        OR (SELECT count(*) FROM p03_pkg_rehearsal.br_control_execution_v1 WHERE state='FAILED')<>6
        OR (SELECT count(*) FROM p03_pkg_rehearsal.br_control_execution_v1 WHERE state='REQUESTED')<>2
        OR (SELECT count(*) FROM p03_pkg_rehearsal.sec_index_fetch_log WHERE status='VERIFIED')<>2
        OR (SELECT count(*) FROM p03_pkg_rehearsal.sec_index_fetch_log WHERE status='FAILED')<>6
        OR NOT EXISTS(SELECT 1 FROM p03_pkg_rehearsal.sec_index_fetch_log WHERE request_id=106
            AND detail='RETENTION_LIMIT')
        OR EXISTS(SELECT 1 FROM p03_pkg_rehearsal.br_control_execution_v1 e
            JOIN p03_pkg_rehearsal.br_bronze_retrieval_event_v1 evt USING(execution_id)
            JOIN p03_pkg_rehearsal.br_bronze_capture_v1 c USING(capture_id)
            JOIN p03_pkg_rehearsal.sec_index_fetch_log l ON l.request_id=e.request_id
            WHERE e.result_ref IS DISTINCT FROM c.capture_id OR evt.response_sha256 IS DISTINCT FROM c.body_sha256
                OR l.response_hash IS DISTINCT FROM md5(convert_from(c.body,'UTF8'))
                OR l.candidate_count<>2) THEN
        RAISE EXCEPTION 'Canonical settlement footprint mismatch';
    END IF;
END $test$;
