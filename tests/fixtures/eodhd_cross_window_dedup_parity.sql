-- Synthetic regression only: fresh disposable local G3 database; no provider request.
-- Install exact shared execution v4, capture v8, EODHD guard and private legacy dependencies first.
-- Run with psql autocommit, not -1. Never use a production or shared TEST database.
DO $test$
DECLARE
    first_day date := date '2026-12-06';
    day_at date;
    dates date[];
    payload bytea;
    price_rows jsonb;
    selected jsonb;
    receipt jsonb;
    eid uuid;
    claim_hash text;
    slot_at timestamptz;
    acquired timestamptz;
    proof jsonb;
    first_cap uuid;
    first_url text;
    request_no int;
BEGIN
    IF current_database()<>'br_p01_concurrency_test'
        OR (SELECT count(*) FROM vault.decrypted_secrets)<>1
        OR NOT EXISTS(SELECT 1 FROM vault.decrypted_secrets
            WHERE name='br_control_eodhd_route_iuit_v1'
            AND decrypted_secret::jsonb->>'retention_evidence'='SYNTHETIC_TEST_ONLY')
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_control_execution_v1)
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_capture_v1)
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1)
        OR EXISTS(SELECT 1 FROM investment_os_internal.eodhd_quota_daily)
        OR EXISTS(SELECT 1 FROM investment_os_internal.eodhd_capture_transport_tickets_v1)
        OR EXISTS(SELECT 1 FROM net._http_response)
        OR EXISTS(SELECT 1 FROM investment_os_internal.eodhd_vintage_receipts)
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_eodhd_current_result_v1)
        OR EXISTS(SELECT 1 FROM public.decision_radar_scoped_raw_facts)
        OR EXISTS(SELECT 1 FROM public.decision_radar_ingestion_receipts)
    THEN RAISE EXCEPTION 'fresh disposable synthetic baseline required'; END IF;
    PERFORM set_config('DateStyle','ISO, YMD',true);
    PERFORM set_config('TimeZone','UTC',true);
    dates := investment_os_internal.eodhd_expected_sessions_v1('IUIT.LSE',first_day-365,first_day-1);
    IF cardinality(dates) NOT BETWEEN 200 AND 260 OR dates IS DISTINCT FROM
        investment_os_internal.eodhd_expected_sessions_v1('IUIT.LSE',first_day-364,first_day)
    THEN RAISE EXCEPTION 'calendar parity prerequisite'; END IF;
    SELECT convert_to(jsonb_agg(jsonb_build_object('date',d,'open',10,'high',12,'low',9,
        'close',11,'adjusted_close',11,'volume',100) ORDER BY d)::text,'UTF8'),
        jsonb_agg(jsonb_build_object('date',d,'value',11) ORDER BY d)
    INTO payload,price_rows FROM unnest(dates) d;
    selected := jsonb_build_object('DR_SCOPE_ETF_DAILY_CLOSE_RAW',price_rows,
        'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',price_rows);
    -- Test-only preexisting reservations model two historical responses.
    -- Do not use the real claim RPC for historical dates; that gate rejects them.
    -- This fixture is not evidence of live claim transport or account entitlement.
    FOR request_no IN 1..2 LOOP
        day_at := first_day+request_no-1;
        slot_at := day_at::timestamptz+interval '12 hours';
        acquired := slot_at+interval '2 seconds';
        eid := gen_random_uuid();
        claim_hash := encode(sha256(convert_to('synthetic-window-'||request_no,'UTF8')),'hex');
        INSERT INTO investment_os_internal.br_control_execution_v1
            (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
        VALUES(eid,'B.EODHD.IUIT.001',slot_at,request_no,claim_hash,slot_at,slot_at+interval '2 minutes');
        -- A guarded historical reservation is inserted unclaimed, then consumes a synthetic claim.
        UPDATE investment_os_internal.br_control_execution_v1
        SET claimed_at=slot_at+interval '1 second' WHERE execution_id=eid;
        INSERT INTO investment_os_internal.eodhd_quota_daily(quota_date,reserved_calls) VALUES(day_at,2);
        INSERT INTO investment_os_internal.eodhd_capture_transport_tickets_v1
            (token_hash,ticker,issued_at,expires_at,claimed_at)
        VALUES(claim_hash,'IUIT',slot_at+interval '1 second',slot_at+interval '2 minutes',
            slot_at+interval '1 second');
        receipt := jsonb_build_object('contract','BR_EODHD_CLAIMED_RECEIPT_V1','status','PASS',
            'execution_id',eid,'process_id','B.EODHD.IUIT.001','ticker','IUIT','symbol','IUIT.LSE',
            'currency','USD','source_url','https://eodhd.com/api/eod/IUIT.LSE?from='
                ||(day_at-365)::text||'&to='||(day_at-1)::text||'&period=d&order=a&fmt=json',
            'media_type','application/json','http_status',200,'provider_requests',2,'identity_verified',true,
            'qualification','APPROVED_SERIES_ONLY','body_sha256',encode(sha256(payload),'hex'),
            'body_base64',replace(encode(payload,'base64'),chr(10),''),'body_bytes',octet_length(payload),
            'retrieved_at',to_char(acquired AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
            'selected',selected);
        INSERT INTO net._http_response(id,created,status_code,timed_out,error_msg,content)
        VALUES(request_no,slot_at,200,false,NULL,receipt::text);
        proof := investment_os_internal.br_eodhd_finalize_receipt_v1(eid);
        IF proof->>'status' IS DISTINCT FROM 'SUCCEEDED'
            THEN RAISE EXCEPTION 'cross-window finalizer %',proof; END IF;
        IF request_no=1 THEN
            first_cap := (proof->>'result_ref')::uuid;
            first_url := receipt->>'source_url';
        ELSIF (proof->>'result_ref')::uuid IS DISTINCT FROM first_cap
            OR receipt->>'source_url'=first_url
        THEN RAISE EXCEPTION 'distinct request, same content required'; END IF;
        DELETE FROM net._http_response WHERE id=request_no;
        proof := investment_os_internal.br_eodhd_finalize_receipt_v1(eid);
        IF proof->>'status' IS DISTINCT FROM 'ALREADY_RECORDED'
            OR proof->'freshness_claim' IS DISTINCT FROM 'false'::jsonb
        THEN RAISE EXCEPTION 'terminal replay'; END IF;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>1
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>2
        OR (SELECT source_url FROM investment_os_internal.br_bronze_capture_v1) IS DISTINCT FROM first_url
        OR (SELECT retrieved_at FROM investment_os_internal.br_bronze_capture_v1)
            IS DISTINCT FROM first_day::timestamptz+interval '12 hours 2 seconds'
        OR (SELECT sum(reserved_calls) FROM investment_os_internal.eodhd_quota_daily)<>4
    THEN RAISE EXCEPTION 'cross-window Bronze cardinality or original provenance'; END IF;
    -- The synthetic price anchor must be inside both fixed historical windows.
    UPDATE investment_os_internal.eodhd_series_gate
    SET evidence=evidence||jsonb_build_object('price_anchors',
        jsonb_build_array(jsonb_build_object('date',dates[1],'raw_close',11)));
END;
$test$;

-- New statement after Bronze commits. Existing Silver methodology treats a changed
-- requested window as a new vintage even when its normalized rows are identical.
DO $test$
DECLARE
    e record;
    decoded jsonb;
    selected jsonb;
    prepared jsonb;
    proof jsonb;
    n int;
    seen int := 0;
BEGIN
    IF current_database()<>'br_p01_concurrency_test'
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>1
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>2
    THEN RAISE EXCEPTION 'cross-window synthetic Bronze prerequisite'; END IF;
    PERFORM set_config('DateStyle','ISO, YMD',true);
    PERFORM set_config('TimeZone','UTC',true);
    FOR e IN SELECT x.execution_id,a.retrieved_at,b.body,b.body_sha256,
        (x.slot_at AT TIME ZONE 'UTC')::date-1 AS target
        FROM investment_os_internal.br_control_execution_v1 x
        JOIN investment_os_internal.br_bronze_retrieval_event_v1 a USING(execution_id)
        JOIN investment_os_internal.br_bronze_capture_v1 b ON b.capture_id=a.capture_id
        WHERE x.state='SUCCEEDED' ORDER BY x.slot_at
    LOOP
        seen := seen+1;
        decoded := investment_os_internal.br_silver_eodhd_decode_close_v1(e.body,e.body_sha256,
            investment_os_internal.eodhd_expected_sessions_v1('IUIT.LSE',e.target-364,e.target));
        selected := jsonb_build_object('DR_SCOPE_ETF_DAILY_CLOSE_RAW',decoded->'raw_rows',
            'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',decoded->'adjusted_rows');
        n := (decoded->>'session_count')::int;
        prepared := investment_os_internal.br_silver_eodhd_prepare_event_v1(
            e.execution_id,statement_timestamp(),selected);
        IF (prepared->>'window_end')::date IS DISTINCT FROM e.target
            OR (prepared->>'retrieved_at')::timestamptz IS DISTINCT FROM e.retrieved_at
        THEN RAISE EXCEPTION 'event window not capture window'; END IF;
        proof := investment_os_internal.br_silver_eodhd_publish_event_v1(e.execution_id,selected);
        IF proof->>'status' IS DISTINCT FROM 'VERIFIED_WRITTEN'
            OR (proof->>'facts_written')::int IS DISTINCT FROM 2*n
        THEN RAISE EXCEPTION 'existing window vintage methodology %',proof->>'status'; END IF;
        proof := investment_os_internal.br_silver_eodhd_publish_event_v1(e.execution_id,selected);
        IF proof->>'status' IS DISTINCT FROM 'ALREADY_RECORDED'
            OR (proof->>'facts_written')::int IS DISTINCT FROM 0
        THEN RAISE EXCEPTION 'Silver replay'; END IF;
    END LOOP;
    IF seen<>2 OR (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1)<>2
        OR (SELECT count(*) FROM investment_os_internal.eodhd_vintage_receipts)<>4
        OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts)<>4
        OR (SELECT count(*) FROM public.decision_radar_scoped_raw_facts)<>4*n
        OR (SELECT count(DISTINCT content_sha256) FROM investment_os_internal.eodhd_vintage_receipts)<>1
        OR (SELECT count(DISTINCT window_end) FROM investment_os_internal.eodhd_vintage_receipts)<>2
    THEN RAISE EXCEPTION 'cross-window Silver parity'; END IF;
END;
$test$;
