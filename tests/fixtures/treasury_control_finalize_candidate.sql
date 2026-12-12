-- Finalize an already bound control attempt, never dispatch or publish canonical facts.
CREATE FUNCTION investment_os_internal.br_bronze_treasury_finalize_control_v1(p_attempt_id uuid)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    a investment_os_internal.br_bronze_control_attempt_v1%ROWTYPE;
    response net._http_response%ROWTYPE;
    receipt jsonb;
    bytes bytea;
    acquired timestamptz;
    media text;
    digest text;
    parsed jsonb;
    saved_id uuid;
    saved_time timestamptz;
    now_at timestamptz := clock_timestamp();
    failure text;
BEGIN
    SELECT * INTO a FROM investment_os_internal.br_bronze_control_attempt_v1
    WHERE attempt_id = p_attempt_id AND source_profile = 'US_TREASURY_STATIC' FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('status','UNKNOWN_ATTEMPT');
    END IF;
    IF a.state <> 'REQUESTED' THEN
        RETURN jsonb_build_object('status',a.state,'capture_id',a.capture_id,'reason',a.reason);
    END IF;
    SELECT * INTO response FROM net._http_response WHERE id = a.request_id;
    IF NOT FOUND THEN
        IF now_at < a.expires_at THEN RETURN jsonb_build_object('status','PENDING'); END IF;
        failure := 'RESPONSE_EXPIRED';
    ELSIF response.created NOT BETWEEN a.requested_at AND a.expires_at
       OR response.status_code IS DISTINCT FROM 200 OR response.timed_out IS TRUE
       OR response.error_msg IS NOT NULL
       OR coalesce(length(response.content),0) NOT BETWEEN 100 AND 90000 THEN
        failure := 'RESPONSE_INVALID';
    ELSE
        BEGIN
            receipt := response.content::jsonb;
            IF receipt->>'status' IS DISTINCT FROM 'PASS'
               OR receipt->>'source_url' IS DISTINCT FROM
                   'https://home.treasury.gov/sites/default/files/interest-rates/yield.xml'
               OR coalesce(receipt->>'media_type','') NOT IN ('application/xml','text/xml')
               OR coalesce(receipt->>'body_sha256','') !~ '^[0-9a-f]{64}$'
               OR coalesce(receipt->>'body_bytes','') !~ '^[0-9]{1,5}$'
               OR coalesce(receipt->>'body_base64','') !~ '^[A-Za-z0-9+/]+={0,2}$'
               OR coalesce(receipt->>'retrieved_at','') !~
                   '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]{1,6})?Z$'
            THEN RAISE EXCEPTION 'INVALID_RECEIPT'; END IF;
            bytes := decode(receipt->>'body_base64','base64');
            acquired := (receipt->>'retrieved_at')::timestamptz;
            media := receipt->>'media_type';
            digest := encode(sha256(bytes),'hex');
            IF octet_length(bytes) NOT BETWEEN 1 AND 65536
               OR octet_length(bytes) IS DISTINCT FROM (receipt->>'body_bytes')::int
               OR digest IS DISTINCT FROM receipt->>'body_sha256'
               OR acquired NOT BETWEEN a.requested_at AND least(a.expires_at,now_at)
               OR abs(extract(epoch FROM acquired-response.created)) > 60
            THEN RAISE EXCEPTION 'INVALID_RECEIPT_BYTES'; END IF;
        EXCEPTION WHEN data_exception OR raise_exception THEN
            failure := 'RESPONSE_INVALID';
        END;
    END IF;
    IF failure IS NULL THEN
        BEGIN
            parsed := investment_os_internal.br_bronze_treasury_parse_snapshot_v1(
                convert_from(bytes,'UTF8'),(acquired AT TIME ZONE 'UTC')::date);
            IF coalesce((parsed->>'row_count')::int,0) NOT BETWEEN 1 AND 63
               OR parsed->>'timestamp_basis' IS DISTINCT FROM 'CURRENT_SNAPSHOT_PUBLICATION_UNKNOWN'
            THEN RAISE EXCEPTION 'INVALID_PARSER_RESULT'; END IF;
        EXCEPTION WHEN data_exception OR raise_exception THEN
            failure := 'PARSER_REJECTED';
        END;
    END IF;
    IF failure IS NOT NULL THEN
        UPDATE investment_os_internal.br_bronze_control_attempt_v1
        SET state='FAILED',finished_at=clock_timestamp(),reason=failure
        WHERE attempt_id=a.attempt_id;
        RETURN jsonb_build_object('status','FAILED','reason',failure);
    END IF;

    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile,source_url,retrieved_at,media_type,parser_version,body)
    VALUES ('US_TREASURY_STATIC',receipt->>'source_url',acquired,media,'1.0.0',bytes)
    ON CONFLICT (source_profile,body_sha256) DO NOTHING;
    SELECT c.capture_id,c.retrieved_at INTO STRICT saved_id,saved_time
    FROM investment_os_internal.br_bronze_capture_v1 c
    WHERE c.source_profile='US_TREASURY_STATIC' AND c.body_sha256=digest AND c.body=bytes;
    IF saved_time > acquired THEN RAISE EXCEPTION 'CAPTURE_OUT_OF_ORDER'; END IF;
    UPDATE investment_os_internal.br_bronze_control_attempt_v1
    SET state='CAPTURED',finished_at=clock_timestamp(),capture_id=saved_id
    WHERE attempt_id=a.attempt_id;
    RETURN jsonb_build_object('status','CAPTURED','capture_id',saved_id,'reason',NULL);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_treasury_finalize_control_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
