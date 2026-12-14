-- Finalize exactly one reserved pg_net response; no caller-provided bytes or authority.
CREATE FUNCTION investment_os_internal.br_eodhd_finalize_receipt_v1(p_execution_id uuid)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
SET DateStyle = 'ISO, YMD'
SET TimeZone = 'UTC'
AS $function$
DECLARE
    a investment_os_internal.br_control_execution_v1%ROWTYPE;
    r net._http_response%ROWTYPE;
    route jsonb;
    receipt jsonb;
    bytes bytea;
    acquired timestamptz;
    saved_id uuid;
    sym text;
    target date;
    url text;
    decoded jsonb;
    selected jsonb;
    failure text;
BEGIN
    SELECT * INTO a FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('status','UNKNOWN_EXECUTION'); END IF;
    route := investment_os_internal.br_eodhd_approved_route_v1(a.process_id);
    IF route IS NULL OR a.transport_kind<>'EDGE_CLAIM' OR a.response_role<>'RECEIPT'
        THEN RETURN jsonb_build_object('status','UNKNOWN_PROCESS'); END IF;
    sym := route->>'symbol';
    target := (a.slot_at AT TIME ZONE 'UTC')::date-1;
    url := 'https://eodhd.com/api/eod/'||sym||'?from='||(target-364)::text
        ||'&to='||target::text||'&period=d&order=a&fmt=json';
    IF a.state='SUCCEEDED' THEN
        IF NOT EXISTS (
            SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 e
            JOIN investment_os_internal.br_bronze_capture_v1 b ON b.capture_id=e.capture_id
            WHERE e.execution_id=a.execution_id AND e.control_request_id=a.request_id
                AND e.capture_id=a.result_ref AND e.response_hash_basis='ORIGINAL_HTTP_BYTES'
                AND b.source_profile='EODHD_CURRENT_EOD_V1'
                AND b.source_url='https://eodhd.com/api/eod/'||sym
                    ||'?from='||to_char((b.retrieved_at AT TIME ZONE 'UTC')::date-365,'YYYY-MM-DD')
                    ||'&to='||to_char((b.retrieved_at AT TIME ZONE 'UTC')::date-1,'YYYY-MM-DD')
                    ||'&period=d&order=a&fmt=json'
                AND b.media_type='application/json' AND b.parser_version='1.0.0'
                AND (e.retrieved_at AT TIME ZONE 'UTC')::date=target+1
                AND e.response_sha256=b.body_sha256 AND b.body_sha256=encode(sha256(b.body),'hex')
                AND e.retrieved_at BETWEEN a.claimed_at AND least(a.expires_at,a.finished_at)
                AND b.retrieved_at<=e.retrieved_at AND b.recorded_at<=e.recorded_at
                AND e.recorded_at<=a.finished_at
        ) THEN RAISE EXCEPTION 'EODHD_TERMINAL_EVIDENCE_CONFLICT'; END IF;
        RETURN jsonb_build_object('status','ALREADY_RECORDED','execution_id',a.execution_id,
            'result_ref',a.result_ref,'freshness_claim',false);
    END IF;
    IF a.state<>'REQUESTED' THEN RETURN jsonb_build_object('status',a.state,'reason',a.reason); END IF;
    IF route->'authorized' IS DISTINCT FROM 'true'::jsonb THEN failure := 'AUTHORIZATION_REVOKED'; END IF;
    IF failure IS NULL THEN
        SELECT * INTO r FROM net._http_response WHERE id=a.request_id;
        IF NOT FOUND THEN
            IF clock_timestamp()<a.expires_at THEN RETURN jsonb_build_object('status','PENDING'); END IF;
            failure := 'RESPONSE_EXPIRED';
        ELSIF a.claimed_at IS NULL OR r.created NOT BETWEEN a.requested_at AND a.expires_at
            OR r.status_code IS DISTINCT FROM 200 OR r.timed_out IS TRUE OR r.error_msg IS NOT NULL
            OR coalesce(octet_length(r.content),0) NOT BETWEEN 100 AND 1600000 THEN
            failure := 'RESPONSE_INVALID';
        END IF;
    END IF;
    IF failure IS NULL THEN
        BEGIN
            receipt := r.content::jsonb;
            IF receipt->>'contract' IS DISTINCT FROM 'BR_EODHD_CLAIMED_RECEIPT_V1'
                OR receipt->>'status' IS DISTINCT FROM 'PASS'
                OR receipt->>'execution_id' IS DISTINCT FROM a.execution_id::text
                OR receipt->>'process_id' IS DISTINCT FROM a.process_id
                OR receipt->>'symbol' IS DISTINCT FROM sym
                OR receipt->>'ticker' IS DISTINCT FROM route->>'ticker'
                OR receipt->>'currency' IS DISTINCT FROM route->>'currency'
                OR receipt->>'source_url' IS DISTINCT FROM url
                OR receipt->>'media_type' IS DISTINCT FROM 'application/json'
                OR receipt->'http_status' IS DISTINCT FROM '200'::jsonb
                OR receipt->'identity_verified' IS DISTINCT FROM 'true'::jsonb
                OR receipt->'provider_requests' IS DISTINCT FROM '2'::jsonb
                OR receipt->>'qualification' IS DISTINCT FROM 'APPROVED_SERIES_ONLY'
                OR coalesce(receipt->>'body_sha256','') !~ '^[0-9a-f]{64}$'
                OR jsonb_typeof(receipt->'body_bytes') IS DISTINCT FROM 'number'
                OR coalesce(receipt->>'body_bytes','') !~ '^[1-9][0-9]{0,6}$'
                OR coalesce(length(receipt->>'body_base64'),0) NOT BETWEEN 4 AND 1398104
                OR coalesce(receipt->>'retrieved_at','') !~
                    '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]{1,6})?Z$'
                THEN RAISE EXCEPTION 'EODHD_RECEIPT_CONTRACT'; END IF;
            bytes := decode(receipt->>'body_base64','base64');
            acquired := (receipt->>'retrieved_at')::timestamptz;
            IF octet_length(bytes) NOT BETWEEN 1 AND 1048576
                OR octet_length(bytes) IS DISTINCT FROM (receipt->>'body_bytes')::int
                OR replace(encode(bytes,'base64'),chr(10),'') IS DISTINCT FROM receipt->>'body_base64'
                OR encode(sha256(bytes),'hex') IS DISTINCT FROM receipt->>'body_sha256'
                OR acquired NOT BETWEEN a.claimed_at AND least(a.expires_at,clock_timestamp())
                OR (acquired AT TIME ZONE 'UTC')::date<>target+1
                OR abs(extract(epoch FROM acquired-r.created))>180
                OR NOT EXISTS (
                    SELECT 1 FROM investment_os_internal.eodhd_capture_transport_tickets_v1 q
                    JOIN investment_os_internal.eodhd_quota_daily d ON d.quota_date=target+1
                    WHERE q.token_hash=a.claim_sha256 AND q.ticker=route->>'ticker'
                        AND q.issued_at=a.claimed_at AND q.claimed_at=a.claimed_at
                        AND acquired BETWEEN q.claimed_at AND q.expires_at AND d.reserved_calls BETWEEN 2 AND 20
                ) THEN RAISE EXCEPTION 'EODHD_BYTES_TIME_OR_RESERVATION'; END IF;
            decoded := investment_os_internal.br_silver_eodhd_decode_close_v1(bytes,receipt->>'body_sha256',
                investment_os_internal.eodhd_expected_sessions_v1(sym,target-364,target));
            IF decoded->>'status' IS DISTINCT FROM 'DECODED_NOT_QUALIFIED'
                THEN RAISE EXCEPTION 'EODHD_DECODE'; END IF;
            selected := jsonb_build_object(route#>>'{codes,0}',decoded->'raw_rows',
                route#>>'{codes,1}',decoded->'adjusted_rows');
            IF receipt->'selected' IS DISTINCT FROM selected THEN RAISE EXCEPTION 'EODHD_SELECTED_PAIR'; END IF;
        EXCEPTION WHEN data_exception OR raise_exception THEN
            failure := 'RESPONSE_INVALID';
        END;
    END IF;
    IF failure IS NULL THEN
        BEGIN
            INSERT INTO investment_os_internal.br_bronze_capture_v1
                (source_profile,source_url,retrieved_at,recorded_at,media_type,parser_version,body)
            VALUES('EODHD_CURRENT_EOD_V1',url,acquired,clock_timestamp(),'application/json','1.0.0',bytes)
            ON CONFLICT(source_profile,body_sha256) DO NOTHING;
            -- The content row keeps its original URL; the execution binds the new request window.
            SELECT b.capture_id INTO STRICT saved_id FROM investment_os_internal.br_bronze_capture_v1 b
            WHERE b.source_profile='EODHD_CURRENT_EOD_V1'
                AND b.source_url='https://eodhd.com/api/eod/'||sym
                    ||'?from='||to_char((b.retrieved_at AT TIME ZONE 'UTC')::date-365,'YYYY-MM-DD')
                    ||'&to='||to_char((b.retrieved_at AT TIME ZONE 'UTC')::date-1,'YYYY-MM-DD')
                    ||'&period=d&order=a&fmt=json'
                AND b.body_sha256=encode(sha256(bytes),'hex') AND b.body=bytes
                AND b.media_type='application/json' AND b.parser_version='1.0.0' AND b.retrieved_at<=acquired;
            INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1
                (execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,retrieved_at)
            VALUES(a.execution_id,a.request_id,saved_id,encode(sha256(bytes),'hex'),'ORIGINAL_HTTP_BYTES',acquired);
            UPDATE investment_os_internal.br_control_execution_v1
            SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=saved_id
            WHERE execution_id=a.execution_id;
        EXCEPTION WHEN data_exception OR integrity_constraint_violation OR no_data_found OR raise_exception THEN
            failure := 'ADAPTER_REJECTED';
        END;
    END IF;
    IF failure IS NOT NULL THEN
        UPDATE investment_os_internal.br_control_execution_v1
        SET state='FAILED',finished_at=clock_timestamp(),reason=failure
        WHERE execution_id=a.execution_id;
        RETURN jsonb_build_object('status','FAILED','reason',failure);
    END IF;
    RETURN jsonb_build_object('status','SUCCEEDED','execution_id',a.execution_id,'result_ref',saved_id);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_eodhd_finalize_receipt_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
