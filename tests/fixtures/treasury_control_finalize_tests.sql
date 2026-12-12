-- Synthetic observations only; real parser, shared storage, attempt and finalizer.
DO $test$
DECLARE
    now_at timestamptz := clock_timestamp();
    ts timestamptz;
    aid uuid;
    other_id uuid;
    out jsonb;
    cid uuid;
    xml text;
    body bytea;
    receipt jsonb;
    expected_digest text;
    failed boolean;
    day_label text;
    n int;
BEGIN
    -- Stable historical slots relative to the test clock; no reliance on network or publication.
    ts := date_trunc('day',now_at AT TIME ZONE 'UTC') AT TIME ZONE 'UTC' - interval '2 days';
    day_label := upper(to_char((ts AT TIME ZONE 'UTC')::date,'DD-MON-YY'));
    xml := '<QR_BC_CM><LIST_G_WEEK_OF_MONTH><G_WEEK_OF_MONTH><LIST_G_NEW_DATE>'
        || '<G_NEW_DATE><BID_CURVE_DATE>' || day_label || '</BID_CURVE_DATE>'
        || '<LIST_G_BC_CAT><G_BC_CAT><BC_3MONTH>4.25</BC_3MONTH><BC_2YEAR>4.0</BC_2YEAR>'
        || '<BC_10YEAR>3.75</BC_10YEAR><BC_30YEAR>4.5</BC_30YEAR>'
        || '</G_BC_CAT></LIST_G_BC_CAT></G_NEW_DATE>'
        || '</LIST_G_NEW_DATE></G_WEEK_OF_MONTH></LIST_G_WEEK_OF_MONTH></QR_BC_CM>';
    body := convert_to(xml,'UTF8');
    expected_digest := encode(sha256(body),'hex');
    receipt := jsonb_build_object(
        'status','PASS','source_url','https://home.treasury.gov/sites/default/files/interest-rates/yield.xml',
        'media_type','application/xml','body_bytes',octet_length(body),
        'body_sha256',encode(sha256(body),'hex'),'body_base64',replace(encode(body,'base64'),E'\n',''),
        'retrieved_at',to_char(ts AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'));
    INSERT INTO investment_os_internal.br_bronze_control_attempt_v1
        (source_profile,slot_date,request_id,requested_at,expires_at)
    VALUES ('US_TREASURY_STATIC',(ts AT TIME ZONE 'UTC')::date,101,ts,ts+interval '2 minutes')
    RETURNING attempt_id INTO aid;
    INSERT INTO net._http_response VALUES (101,200,false,NULL,ts+interval '1 second',receipt::text);
    out := investment_os_internal.br_bronze_treasury_finalize_control_v1(aid);
    IF out->>'status' IS DISTINCT FROM 'CAPTURED' THEN RAISE EXCEPTION 'TEST_CAPTURE'; END IF;
    cid := (out->>'capture_id')::uuid;
    IF out IS DISTINCT FROM investment_os_internal.br_bronze_treasury_finalize_control_v1(aid)
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1) <> 1
       OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_capture_v1
           WHERE capture_id=cid AND body_sha256=expected_digest AND retrieved_at=ts)
    THEN RAISE EXCEPTION 'TEST_REPLAY'; END IF;

    failed := false;
    BEGIN
        INSERT INTO investment_os_internal.br_bronze_control_attempt_v1
            (source_profile,slot_date,request_id,requested_at,expires_at)
        VALUES ('US_TREASURY_STATIC',(ts AT TIME ZONE 'UTC')::date,102,ts,ts+interval '2 minutes');
    EXCEPTION WHEN unique_violation THEN failed := true;
    END;
    IF NOT failed THEN RAISE EXCEPTION 'TEST_DUPLICATE_SLOT'; END IF;

    -- Same content on the next UTC slot: preserve the first capture and its acquisition time.
    ts := ts + interval '1 day';
    receipt := jsonb_set(receipt,'{retrieved_at}',
        to_jsonb(to_char(ts AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"')));
    INSERT INTO investment_os_internal.br_bronze_control_attempt_v1
        (source_profile,slot_date,request_id,requested_at,expires_at)
    VALUES ('US_TREASURY_STATIC',(ts AT TIME ZONE 'UTC')::date,103,ts,ts+interval '2 minutes')
    RETURNING attempt_id INTO other_id;
    INSERT INTO net._http_response VALUES (103,200,false,NULL,ts,receipt::text);
    out := investment_os_internal.br_bronze_treasury_finalize_control_v1(other_id);
    IF out->>'status' IS DISTINCT FROM 'CAPTURED' OR (out->>'capture_id')::uuid IS DISTINCT FROM cid
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1) <> 1
    THEN RAISE EXCEPTION 'TEST_CONTENT_DEDUP'; END IF;

    -- Historical distinct slots with invalid digest, HTTP error and absent response.
    FOR n IN 1..3 LOOP
        ts := date_trunc('day',now_at AT TIME ZONE 'UTC') AT TIME ZONE 'UTC' - (n+2)*interval '1 day';
        INSERT INTO investment_os_internal.br_bronze_control_attempt_v1
            (source_profile,slot_date,request_id,requested_at,expires_at)
        VALUES ('US_TREASURY_STATIC',(ts AT TIME ZONE 'UTC')::date,200+n,ts,ts+interval '2 minutes')
        RETURNING attempt_id INTO other_id;
        IF n=1 THEN
            INSERT INTO net._http_response VALUES
                (201,200,false,NULL,ts,jsonb_set(receipt,'{body_sha256}',to_jsonb(repeat('0',64)))::text);
        ELSIF n=2 THEN
            INSERT INTO net._http_response VALUES (202,502,false,NULL,ts,receipt::text);
        END IF;
        out := investment_os_internal.br_bronze_treasury_finalize_control_v1(other_id);
        IF out->>'status' IS DISTINCT FROM 'FAILED'
           OR out->>'reason' IS DISTINCT FROM
              (CASE WHEN n=3 THEN 'RESPONSE_EXPIRED' ELSE 'RESPONSE_INVALID' END)
        THEN RAISE EXCEPTION 'TEST_INVALID_RESPONSE'; END IF;
    END LOOP;
    -- One fresh slot stays pending until an actual response or expiry.
    ts := clock_timestamp();
    INSERT INTO investment_os_internal.br_bronze_control_attempt_v1
        (source_profile,slot_date,request_id,requested_at,expires_at)
    VALUES ('US_TREASURY_STATIC',(ts AT TIME ZONE 'UTC')::date,300,ts,ts+interval '2 minutes')
    RETURNING attempt_id INTO other_id;
    out := investment_os_internal.br_bronze_treasury_finalize_control_v1(other_id);
    IF out->>'status' IS DISTINCT FROM 'PENDING'
       OR investment_os_internal.br_bronze_treasury_finalize_control_v1(gen_random_uuid())->>'status'
           IS DISTINCT FROM 'UNKNOWN_ATTEMPT'
    THEN RAISE EXCEPTION 'TEST_PENDING_OR_UNKNOWN'; END IF;

    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1) <> 1
       OR has_function_privilege('anon',
           'investment_os_internal.br_bronze_treasury_finalize_control_v1(uuid)','EXECUTE')
       OR has_function_privilege('service_role',
           'investment_os_internal.br_bronze_treasury_finalize_control_v1(uuid)','EXECUTE')
       OR has_any_column_privilege('authenticated',
           'investment_os_internal.br_bronze_control_attempt_v1','INSERT')
    THEN RAISE EXCEPTION 'TEST_ACL_OR_UNEXPECTED_CAPTURE'; END IF;
END;
$test$;
