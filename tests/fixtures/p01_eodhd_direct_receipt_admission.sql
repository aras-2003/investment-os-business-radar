-- All cases synthetic; exact shared v8/v4, guard, route, claim and decoder; mocked private boundaries.
ALTER TABLE investment_os_internal.br_bronze_retrieval_event_v1
    ADD CONSTRAINT fixture_force_event_failure CHECK(control_request_id<>8);
DO $test$
DECLARE
    eid uuid;
    token text;
    now_at timestamptz;
    target date := (clock_timestamp() AT TIME ZONE 'UTC')::date-1;
    dates date[];
    body bytea;
    payload bytea;
    rows jsonb;
    proof jsonb;
    receipt jsonb;
    variant int;
    claimed timestamptz;
    first_cap uuid;
    original_retrieved timestamptz;
    cfg text;
    expected_reason text;
BEGIN
    dates := investment_os_internal.eodhd_expected_sessions_v1('IUIT.LSE',target-364,target);
    IF cardinality(dates) NOT BETWEEN 200 AND 260 THEN RAISE EXCEPTION 'test calendar'; END IF;
    SELECT convert_to(jsonb_agg(jsonb_build_object('date',d,'open',10,'high',12,'low',9,
        'close',11,'adjusted_close',11,'volume',100) ORDER BY d)::text,'UTF8'),
        jsonb_agg(jsonb_build_object('date',d,'value',11) ORDER BY d)
    INTO body,rows FROM unnest(dates) d;
    SELECT decrypted_secret INTO cfg FROM vault.decrypted_secrets;
    IF investment_os_internal.br_eodhd_approved_route_v1('B.EODHD.AAPL.001') IS NOT NULL
        OR investment_os_internal.br_eodhd_approved_route_v1('B.EODHD.CLD.001')->'authorized'
            IS DISTINCT FROM 'false'::jsonb THEN RAISE EXCEPTION 'route authorization'; END IF;
    FOR variant IN 1..10 LOOP
        eid := gen_random_uuid();
        token := lpad(variant::text,64,'0');
        now_at := clock_timestamp();
        INSERT INTO investment_os_internal.br_control_execution_v1
            (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
        VALUES(eid,'B.EODHD.IUIT.001',now_at,variant,encode(sha256(convert_to(token,'UTF8')),'hex'),
            now_at,now_at+interval '2 minutes');
        IF variant=1 THEN
            proof := investment_os_internal.br_eodhd_claim_and_reserve_v1(eid,repeat('f',64));
            IF proof->'allowed' IS DISTINCT FROM 'false'::jsonb THEN RAISE EXCEPTION 'wrong token'; END IF;
        END IF;
        IF variant=10 THEN
            UPDATE investment_os_internal.eodhd_quota_daily SET reserved_calls=20;
            proof := investment_os_internal.br_eodhd_claim_and_reserve_v1(eid,token);
            IF proof->'allowed' IS DISTINCT FROM 'false'::jsonb
                OR EXISTS(SELECT 1 FROM investment_os_internal.br_control_execution_v1
                    WHERE execution_id=eid AND claimed_at IS NOT NULL)
                OR EXISTS(SELECT 1 FROM investment_os_internal.eodhd_capture_transport_tickets_v1
                    WHERE token_hash=encode(sha256(convert_to(token,'UTF8')),'hex'))
                THEN RAISE EXCEPTION 'quota rollback'; END IF;
            CONTINUE;
        END IF;
        proof := investment_os_internal.br_eodhd_claim_and_reserve_v1(eid,token);
        IF proof->'allowed' IS DISTINCT FROM 'true'::jsonb THEN RAISE EXCEPTION 'claim % %',variant,proof; END IF;
        proof := investment_os_internal.br_eodhd_claim_and_reserve_v1(eid,token);
        IF proof->'allowed' IS DISTINCT FROM 'false'::jsonb THEN RAISE EXCEPTION 'claim replay'; END IF;
        IF (SELECT reserved_calls FROM investment_os_internal.eodhd_quota_daily)<>2*variant
            THEN RAISE EXCEPTION 'quota count'; END IF;
        SELECT claimed_at INTO claimed FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=eid;
        proof := investment_os_internal.br_eodhd_finalize_direct_v1(eid,NULL,NULL);
        IF proof->>'status' IS DISTINCT FROM 'PENDING' THEN RAISE EXCEPTION 'pending'; END IF;
        payload := body;
        IF variant=8 THEN
            payload := convert_to(replace(convert_from(body,'UTF8'),'"volume": 100','"volume": 101'),'UTF8');
            IF payload=body THEN RAISE EXCEPTION 'fault injection requires distinct body'; END IF;
        END IF;
        receipt := jsonb_build_object('contract','BR_EODHD_CLAIMED_RECEIPT_V1','status','PASS',
            'execution_id',eid,'process_id','B.EODHD.IUIT.001','ticker','IUIT','symbol','IUIT.LSE','currency','USD',
            'source_url','https://eodhd.com/api/eod/IUIT.LSE?from='||(target-364)::text
                ||'&to='||target::text||'&period=d&order=a&fmt=json',
            'media_type','application/json','http_status',200,'provider_requests',2,'identity_verified',true,
            'qualification','APPROVED_SERIES_ONLY','body_sha256',encode(sha256(payload),'hex'),
            'body_base64',replace(encode(payload,'base64'),chr(10),''),'body_bytes',octet_length(payload),
            'retrieved_at',to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
            'selected',jsonb_build_object('DR_SCOPE_ETF_DAILY_CLOSE_RAW',rows,
                'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',rows));
        IF variant=1 THEN PERFORM set_config('p01.fixture_replay_receipt',receipt::text,true); END IF;
        IF variant=3 THEN receipt := receipt||'{"process_id":"B.EODHD.WRONG.001"}'; END IF;
        IF variant=4 THEN receipt := receipt||jsonb_build_object('body_sha256',repeat('0',64)); END IF;
        IF variant=5 THEN receipt := receipt||'{"selected":{}}'; END IF;
        IF variant=6 THEN
            UPDATE vault.decrypted_secrets SET decrypted_secret=(cfg::jsonb||'{"raw_retention_approved":false}')::text;
        END IF;
        IF variant=7 THEN DELETE FROM investment_os_internal.eodhd_capture_transport_tickets_v1
            WHERE token_hash=encode(sha256(convert_to(token,'UTF8')),'hex'); END IF;
        IF variant=9 THEN receipt := receipt||'{"source_url":"https://eodhd.com/api/eod/CLD.WAR"}'; END IF;
        INSERT INTO net._http_response VALUES(variant,claimed,200,false,NULL,receipt::text);

        IF variant<>6 THEN
            proof := investment_os_internal.br_eodhd_finalize_direct_v1(eid,NULL,NULL);
            IF proof->>'status' IS DISTINCT FROM 'PENDING' THEN RAISE EXCEPTION 'forged queue response'; END IF;
        END IF;
        proof := investment_os_internal.br_eodhd_finalize_direct_v1(eid,repeat('f',64),receipt);
        IF proof->>'status' IS DISTINCT FROM 'CLAIM_REJECTED' THEN RAISE EXCEPTION 'wrong receipt token'; END IF;
        proof := investment_os_internal.br_eodhd_finalize_direct_v1(eid,token,receipt);
        IF variant<=2 THEN
            IF proof->>'status' IS DISTINCT FROM 'SUCCEEDED' THEN RAISE EXCEPTION 'finalize % %',variant,proof; END IF;
            IF variant=1 THEN
                first_cap := (proof->>'result_ref')::uuid;
                SELECT retrieved_at INTO original_retrieved FROM investment_os_internal.br_bronze_capture_v1;
            ELSIF (proof->>'result_ref')::uuid IS DISTINCT FROM first_cap
                THEN RAISE EXCEPTION 'content dedup'; END IF;
            DELETE FROM net._http_response WHERE id=variant;
            proof := investment_os_internal.br_eodhd_finalize_direct_v1(eid,NULL,NULL);
            IF proof->>'status' IS DISTINCT FROM 'ALREADY_RECORDED'
                OR proof->'freshness_claim' IS DISTINCT FROM 'false'::jsonb
                THEN RAISE EXCEPTION 'terminal replay'; END IF;
        ELSE
            expected_reason := CASE variant WHEN 6 THEN 'AUTHORIZATION_REVOKED'
                WHEN 8 THEN 'ADAPTER_REJECTED' ELSE 'RESPONSE_INVALID' END;
            IF proof->>'status' IS DISTINCT FROM 'FAILED' OR proof->>'reason' IS DISTINCT FROM expected_reason
                THEN RAISE EXCEPTION 'negative % %',variant,proof; END IF;
            IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>1
                OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>2
                THEN RAISE EXCEPTION 'failed attempt persisted evidence'; END IF;
        END IF;
        UPDATE vault.decrypted_secrets SET decrypted_secret=cfg;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>1
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>2
        OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1 WHERE state='SUCCEEDED')<>2
        OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1 WHERE state='FAILED')<>7
        OR (SELECT retrieved_at FROM investment_os_internal.br_bronze_capture_v1)<>original_retrieved
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1
            WHERE capture_id=first_cap AND response_sha256=encode(sha256(body),'hex'))<>2
        THEN RAISE EXCEPTION 'final cardinality'; END IF;
    IF EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 e
        JOIN investment_os_internal.br_control_execution_v1 x USING(execution_id)
        JOIN investment_os_internal.br_bronze_capture_v1 b ON b.capture_id=e.capture_id
        WHERE NOT (b.recorded_at<=e.recorded_at AND e.recorded_at<=x.finished_at))
        THEN RAISE EXCEPTION 'PIT order'; END IF;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_function_privilege(r,'investment_os_internal.br_eodhd_finalize_direct_v1(uuid,text,jsonb)','EXECUTE')
        OR has_function_privilege(r,'investment_os_internal.br_eodhd_claim_and_reserve_v1(uuid,text)','EXECUTE'))
        THEN RAISE EXCEPTION 'ACL'; END IF;
END;
$test$;


DO $expiry$
DECLARE
    eid uuid := gen_random_uuid();
    now_at timestamptz := clock_timestamp();
    proof jsonb;
BEGIN
    INSERT INTO investment_os_internal.br_control_execution_v1
     (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES(eid,'B.EODHD.IUIT.001',now_at-interval '4 seconds',100,
      encode(sha256(convert_to(repeat('e',64),'UTF8')),'hex'),
      now_at-interval '4 seconds',now_at-interval '1 second');
    INSERT INTO net._http_response VALUES(100,now_at,200,false,NULL,'{"status":"PASS"}');
    proof := investment_os_internal.br_eodhd_finalize_direct_v1(eid,NULL,NULL);
    IF proof->>'status' IS DISTINCT FROM 'FAILED' OR proof->>'reason' IS DISTINCT FROM 'RESPONSE_EXPIRED'
       OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=eid)
    THEN RAISE EXCEPTION 'EXPIRY_UNTRUSTED_QUEUE'; END IF;
END;
$expiry$;
DO $acl$
BEGIN
 IF has_function_privilege('anon','public.br_worker_submit_eodhd_receipt_v1(uuid,text,jsonb)','EXECUTE')
    OR has_function_privilege('authenticated','public.br_worker_submit_eodhd_receipt_v1(uuid,text,jsonb)','EXECUTE')
    OR NOT has_function_privilege('service_role','public.br_worker_submit_eodhd_receipt_v1(uuid,text,jsonb)','EXECUTE')
 THEN RAISE EXCEPTION 'DIRECT_ACL'; END IF;
END;
$acl$;
GRANT USAGE ON SCHEMA public, br_worker_private TO service_role;
SELECT set_config('p01.fixture_replay_id',(SELECT execution_id::text
    FROM investment_os_internal.br_control_execution_v1 WHERE request_id=1),true);
SET LOCAL ROLE service_role;
SET LOCAL request.jwt.claims='{"role":"authenticated"}';
DO $denied$
BEGIN
 IF public.br_worker_submit_eodhd_receipt_v1(gen_random_uuid(),repeat('1',64),'{}')->>'status'
    IS DISTINCT FROM 'CLAIM_REJECTED' THEN RAISE EXCEPTION 'JWT rejected'; END IF;
END;
$denied$;
SET LOCAL request.jwt.claims='{"role":"service_role"}';
DO $allowed$
BEGIN
 IF public.br_worker_submit_eodhd_receipt_v1(gen_random_uuid(),repeat('1',64),'{}')->>'status'
    IS DISTINCT FROM 'UNKNOWN_EXECUTION' THEN RAISE EXCEPTION 'service role route'; END IF;
 IF public.br_worker_submit_eodhd_receipt_v1(current_setting('p01.fixture_replay_id')::uuid,
    lpad('1',64,'0'),current_setting('p01.fixture_replay_receipt')::jsonb)->>'status'
    IS DISTINCT FROM 'ALREADY_RECORDED'
 THEN RAISE EXCEPTION 'authenticated terminal replay'; END IF;
 IF public.br_worker_submit_eodhd_receipt_v1(current_setting('p01.fixture_replay_id')::uuid,
    lpad('1',64,'0'),'{}')->>'status' IS DISTINCT FROM 'CLAIM_REJECTED'
 THEN RAISE EXCEPTION 'conflicting terminal replay'; END IF;
 IF public.br_worker_submit_eodhd_receipt_v1(gen_random_uuid(),repeat('1',64),NULL)->>'status'
    IS DISTINCT FROM 'CLAIM_REJECTED' THEN RAISE EXCEPTION 'expiry private'; END IF;
END;
$allowed$;
RESET ROLE;
