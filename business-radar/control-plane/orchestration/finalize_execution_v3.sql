-- Finalize one trusted Treasury response and append its distinct retrieval event.
CREATE FUNCTION investment_os_internal.br_control_finalize_execution_v3(p_execution_id uuid)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    a investment_os_internal.br_control_execution_v1%ROWTYPE;
    r net._http_response%ROWTYPE;
    cfg jsonb;
    receipt jsonb;
    bytes bytea;
    acquired timestamptz;
    saved_id uuid;
    failure text;
    now_at timestamptz;
BEGIN
    SELECT * INTO a FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('status','UNKNOWN_EXECUTION'); END IF;
    IF a.state <> 'REQUESTED' THEN
        RETURN jsonb_build_object('status',a.state,'result_ref',a.result_ref,'reason',a.reason);
    END IF;
    IF a.process_id <> 'B.TREASURY.CAPTURE.001'
       OR a.transport_kind <> 'EDGE_CLAIM' OR a.response_role <> 'RECEIPT' THEN
        RETURN jsonb_build_object('status','UNKNOWN_PROCESS');
    END IF;
    now_at := clock_timestamp();
    BEGIN
        SELECT decrypted_secret::jsonb INTO STRICT cfg FROM vault.decrypted_secrets
        WHERE name='br_control_treasury_route_v1';
        IF cfg->>'process_id' IS DISTINCT FROM a.process_id
           OR cfg->>'source_profile' IS DISTINCT FROM 'US_TREASURY_STATIC'
           OR cfg->'approved' IS DISTINCT FROM 'true'::jsonb THEN
            failure := 'AUTHORIZATION_REVOKED';
        END IF;
    EXCEPTION WHEN no_data_found OR too_many_rows OR data_exception THEN
        failure := 'AUTHORIZATION_REVOKED';
    END;
    IF failure IS NULL THEN
        SELECT * INTO r FROM net._http_response WHERE id=a.request_id;
        IF NOT FOUND THEN
            IF now_at < a.expires_at THEN RETURN jsonb_build_object('status','PENDING'); END IF;
            failure := 'RESPONSE_EXPIRED';
        ELSIF a.claimed_at IS NULL
           -- pg_net created defaults to now(): transport transaction start, not receipt arrival.
           OR r.created NOT BETWEEN a.requested_at AND a.expires_at
           OR r.status_code IS DISTINCT FROM 200 OR r.timed_out IS TRUE
           OR r.error_msg IS NOT NULL OR coalesce(length(r.content),0) NOT BETWEEN 100 AND 90000 THEN
            failure := 'RESPONSE_INVALID';
        END IF;
    END IF;
    IF failure IS NULL THEN
        BEGIN
            receipt := r.content::jsonb;
            IF receipt->>'status' IS DISTINCT FROM 'PASS'
               OR receipt->>'execution_id' IS DISTINCT FROM a.execution_id::text
               OR receipt->>'process_id' IS DISTINCT FROM a.process_id
               OR receipt->>'source_url' IS DISTINCT FROM
                   'https://home.treasury.gov/sites/default/files/interest-rates/yield.xml'
               OR coalesce(receipt->>'media_type','') NOT IN ('application/xml','text/xml')
               OR coalesce(receipt->>'body_sha256','') !~ '^[0-9a-f]{64}$'
               OR coalesce(receipt->>'body_bytes','') !~ '^[0-9]{1,5}$'
               OR coalesce(receipt->>'body_base64','') !~ '^[A-Za-z0-9+/]+={0,2}$'
               OR coalesce(receipt->>'retrieved_at','') !~
                   '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]{1,6})?Z$'
            THEN RAISE EXCEPTION 'RECEIPT_CONTRACT'; END IF;
            bytes := decode(receipt->>'body_base64','base64');
            acquired := (receipt->>'retrieved_at')::timestamptz;
            IF octet_length(bytes) NOT BETWEEN 1 AND 65536
               OR octet_length(bytes) IS DISTINCT FROM (receipt->>'body_bytes')::int
               OR encode(sha256(bytes),'hex') IS DISTINCT FROM receipt->>'body_sha256'
               OR acquired NOT BETWEEN a.claimed_at AND least(a.expires_at,statement_timestamp())
               OR abs(extract(epoch FROM acquired-r.created)) > 60 THEN
                RAISE EXCEPTION 'RECEIPT_BYTES_OR_TIME';
            END IF;
        EXCEPTION WHEN data_exception OR raise_exception THEN
            failure := 'RESPONSE_INVALID';
        END;
    END IF;
    IF failure IS NULL THEN
        BEGIN
            saved_id := investment_os_internal.br_bronze_treasury_capture_snapshot_v1(
                bytes,receipt->>'media_type',acquired);
        EXCEPTION WHEN data_exception OR raise_exception THEN
            failure := 'ADAPTER_REJECTED';
        END;
    END IF;
    IF failure IS NOT NULL THEN
        UPDATE investment_os_internal.br_control_execution_v1
        SET state='FAILED',finished_at=clock_timestamp(),reason=failure
        WHERE execution_id=a.execution_id;
        RETURN jsonb_build_object('status','FAILED','result_ref',NULL,'reason',failure);
    END IF;
    -- Only trusted receipt bytes verified above can create this event.
    INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1 (
        execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,retrieved_at
    ) VALUES (a.execution_id,a.request_id,saved_id,encode(sha256(bytes),'hex'),
        'ORIGINAL_HTTP_BYTES',acquired);
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=saved_id
    WHERE execution_id=a.execution_id;
    RETURN jsonb_build_object('status','SUCCEEDED','result_ref',saved_id,'reason',NULL);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_finalize_execution_v3(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
