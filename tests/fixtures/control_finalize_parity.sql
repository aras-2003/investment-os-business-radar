-- Exercise the registered dispatch -> claim -> bound response -> Bronze -> terminal replay.
DO $test$
DECLARE
    p text := 'B.TREASURY.CAPTURE.001';
    route text := 'br_control_treasury_route_v1';
    jwt text := 'synthetic.' || rtrim(translate(encode(convert_to('{"role":"anon"}','UTF8'),'base64'),
        '+/','-_'),'=') || '.synthetic';
    cfg jsonb;
    e uuid;
    cid uuid;
    q net.mock_queue%ROWTYPE;
    out jsonb;
    a timestamptz;
    ts timestamptz := statement_timestamp()-interval '10 minutes';
    label text;
    data bytea;
    receipt jsonb;
    sig text := 'investment_os_internal.br_control_finalize_execution_v1(uuid)';
    scenario int;
BEGIN
    cfg := jsonb_build_object('process_id',p,'source_profile','US_TREASURY_STATIC',
        'approved',true,'enabled',true,'project_url','https://abcdefghijklmnopqrst.supabase.co',
        'anon_jwt',jwt,'due_hour_utc',0);
    INSERT INTO vault.decrypted_secrets VALUES (route,cfg::text);
    out := investment_os_internal.br_control_dispatch_execution_v1(p);
    IF out->>'status' IS DISTINCT FROM 'REQUESTED' THEN RAISE EXCEPTION 'FINALIZE_DISPATCH'; END IF;
    e := (out->>'execution_id')::uuid;
    SELECT * INTO STRICT q FROM net.mock_queue;
    IF investment_os_internal.br_control_finalize_execution_v1(e)->>'status' IS DISTINCT FROM 'PENDING'
    THEN RAISE EXCEPTION 'FINALIZE_PENDING'; END IF;
    IF NOT investment_os_internal.br_control_claim_execution_v1(e,p,q.headers->>'x-br-claim-token')
    THEN RAISE EXCEPTION 'FINALIZE_CLAIM'; END IF;
    -- The synthetic response is acquired in a prior SQL statement in real execution.
    -- Normalize fixture timestamps to the statement boundary, never alter real rows.
    UPDATE investment_os_internal.br_control_execution_v1
    SET requested_at=statement_timestamp()-interval '2 seconds',
        claimed_at=statement_timestamp()-interval '1 second',
        slot_at=statement_timestamp()-interval '2 seconds'
    WHERE execution_id=e;
    a := statement_timestamp();
    label := upper(to_char((a AT TIME ZONE 'UTC')::date,'DD-MON-YY'));
    data := convert_to('<QR_BC_CM><LIST_G_WEEK_OF_MONTH><G_WEEK_OF_MONTH><LIST_G_NEW_DATE>'
        || '<G_NEW_DATE><BID_CURVE_DATE>' || label || '</BID_CURVE_DATE>'
        || '<LIST_G_BC_CAT><G_BC_CAT><BC_3MONTH>4.25</BC_3MONTH><BC_2YEAR>4.0</BC_2YEAR>'
        || '<BC_10YEAR>3.75</BC_10YEAR><BC_30YEAR>4.5</BC_30YEAR>'
        || '</G_BC_CAT></LIST_G_BC_CAT></G_NEW_DATE>'
        || '</LIST_G_NEW_DATE></G_WEEK_OF_MONTH></LIST_G_WEEK_OF_MONTH></QR_BC_CM>','UTF8');
    receipt := jsonb_build_object('status','PASS','execution_id',e,'process_id',p,
        'source_url','https://home.treasury.gov/sites/default/files/interest-rates/yield.xml',
        'media_type','application/xml','body_bytes',octet_length(data),
        'body_sha256',encode(sha256(data),'hex'),'body_base64',replace(encode(data,'base64'),E'\n',''),
        'retrieved_at',to_char(a AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));
    INSERT INTO net._http_response VALUES (q.id,200,false,NULL,a,receipt::text);
    out := investment_os_internal.br_control_finalize_execution_v1(e);
    IF out->>'status' IS DISTINCT FROM 'SUCCEEDED' THEN RAISE EXCEPTION 'FINALIZE_SUCCESS'; END IF;
    cid := (out->>'result_ref')::uuid;
    IF cid IS NULL OR out IS DISTINCT FROM investment_os_internal.br_control_finalize_execution_v1(e)
       OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_capture_v1
           WHERE capture_id=cid AND body_sha256=encode(sha256(data),'hex'))
       OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
           WHERE execution_id=e AND state='SUCCEEDED' AND result_ref=cid)
    THEN RAISE EXCEPTION 'FINALIZE_REPLAY'; END IF;

    -- Missing claim, wrong identity, invalid digest, expired response and revoked authority.
    FOR scenario IN 1..5 LOOP
        e := gen_random_uuid();
        INSERT INTO investment_os_internal.br_control_execution_v1
            (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at,claimed_at)
        VALUES (e,p,ts-scenario*interval '1 day',5000+scenario,
            encode(sha256(convert_to(e::text,'UTF8')),'hex'),ts,ts+interval '2 minutes',
            CASE WHEN scenario=1 THEN NULL ELSE ts END);
        IF scenario<>4 THEN
            INSERT INTO net._http_response VALUES (5000+scenario,200,false,NULL,ts,
                (CASE WHEN scenario=2 THEN receipt
                 ELSE jsonb_set(jsonb_set(receipt,'{execution_id}',to_jsonb(e)),
                      '{body_sha256}',to_jsonb(repeat('0',64))) END)::text);
        END IF;
        IF scenario=5 THEN
            UPDATE vault.decrypted_secrets SET decrypted_secret=jsonb_set(cfg,'{approved}','false')::text
            WHERE name=route;
        END IF;
        out := investment_os_internal.br_control_finalize_execution_v1(e);
        IF out->>'status' IS DISTINCT FROM 'FAILED'
           OR out->>'reason' IS DISTINCT FROM (CASE WHEN scenario=4 THEN 'RESPONSE_EXPIRED'
               WHEN scenario=5 THEN 'AUTHORIZATION_REVOKED' ELSE 'RESPONSE_INVALID' END)
        THEN RAISE EXCEPTION 'FINALIZE_NEGATIVE'; END IF;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1) <> 1
       OR has_function_privilege('anon',sig,'EXECUTE')
       OR has_function_privilege('authenticated',sig,'EXECUTE')
       OR has_function_privilege('service_role',sig,'EXECUTE')
    THEN RAISE EXCEPTION 'FINALIZE_ACL_OR_COUNT'; END IF;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE process_id=p;
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=cid;
    DELETE FROM net._http_response;
    DELETE FROM net.mock_queue WHERE id=q.id;
    DELETE FROM vault.decrypted_secrets WHERE name=route;
END;
$test$;
