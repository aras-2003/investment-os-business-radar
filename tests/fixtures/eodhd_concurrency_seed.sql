-- Synthetic only; use the exact G3 trusted setup in a disposable local database.
SET LOCAL TimeZone='UTC';
SET LOCAL DateStyle='ISO, YMD';
CREATE TABLE investment_os_internal.p01_case_input(case_no int PRIMARY KEY,execution_id uuid,selected jsonb);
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
BEGIN
    dates := investment_os_internal.eodhd_expected_sessions_v1('IUIT.LSE',target-364,target);
    IF cardinality(dates) NOT BETWEEN 200 AND 260 THEN RAISE EXCEPTION 'test calendar'; END IF;
    SELECT convert_to(jsonb_agg(jsonb_build_object('date',d,'open',10,'high',12,'low',9,
        'close',11,'adjusted_close',11,'volume',100) ORDER BY d)::text,'UTF8'),
        jsonb_agg(jsonb_build_object('date',d,'value',11) ORDER BY d)
    INTO body,rows FROM unnest(dates) d;
    FOR variant IN 1..4 LOOP
        eid := gen_random_uuid();
        token := lpad(variant::text,64,'0');
        now_at := clock_timestamp();
        INSERT INTO investment_os_internal.br_control_execution_v1
            (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
        VALUES(eid,'B.EODHD.IUIT.001',now_at,variant,encode(sha256(convert_to(token,'UTF8')),'hex'),
            now_at,now_at+interval '2 minutes');
        proof := investment_os_internal.br_eodhd_claim_and_reserve_v1(eid,token);
        IF proof->'allowed' IS DISTINCT FROM 'true'::jsonb THEN RAISE EXCEPTION 'claim % %',variant,proof; END IF;
        proof := investment_os_internal.br_eodhd_claim_and_reserve_v1(eid,token);
        IF proof->'allowed' IS DISTINCT FROM 'false'::jsonb THEN RAISE EXCEPTION 'claim replay'; END IF;
        IF (SELECT reserved_calls FROM investment_os_internal.eodhd_quota_daily)<>2*variant
            THEN RAISE EXCEPTION 'quota count'; END IF;
        SELECT claimed_at INTO claimed FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=eid;
        proof := investment_os_internal.br_eodhd_finalize_receipt_v1(eid);
        IF proof->>'status' IS DISTINCT FROM 'PENDING' THEN RAISE EXCEPTION 'pending'; END IF;
        payload := body;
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
        INSERT INTO net._http_response VALUES(variant,claimed,200,false,NULL,receipt::text);
        INSERT INTO investment_os_internal.p01_case_input VALUES(variant,eid,receipt->'selected');
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>0
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>0
        OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1 WHERE state='REQUESTED')<>4
        THEN RAISE EXCEPTION 'seed must leave four pending requests'; END IF;
END;
$test$;
