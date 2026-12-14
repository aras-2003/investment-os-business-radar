-- Disposable synthetic integration only. Install admitted event schema, v3,
-- Silver/H15, Gold/report binder and mock Vault/pg_net before this fixture.
-- Execute in an outer transaction that rolls back; never run on PROD.
DO $verify$
DECLARE
    t timestamptz:=statement_timestamp()-interval '10 seconds';
    p text:='B.TREASURY.CAPTURE.001';
    u text:='https://home.treasury.gov/sites/default/files/interest-rates/yield.xml';
    data bytea;
    receipt jsonb;
    e uuid;
    c uuid;
    first_id uuid;
    first_execution uuid;
    first_finished timestamptz;
    first_context jsonb;
    out jsonb;
    report jsonb;
    bound record;
    i int;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM vault.decrypted_secrets WHERE name='br_control_treasury_route_v1') THEN
        INSERT INTO vault.decrypted_secrets VALUES ('br_control_treasury_route_v1',
            jsonb_build_object('process_id',p,'source_profile','US_TREASURY_STATIC','approved',true)::text);
    END IF;
    data:=convert_to('<QR_BC_CM><LIST_G_WEEK_OF_MONTH><G_WEEK_OF_MONTH><LIST_G_NEW_DATE>'
        || '<G_NEW_DATE><BID_CURVE_DATE>' || upper(to_char((t AT TIME ZONE 'UTC')::date,'DD-MON-YY'))
        || '</BID_CURVE_DATE><LIST_G_BC_CAT><G_BC_CAT><BC_3MONTH>4.27</BC_3MONTH><BC_2YEAR>4.0</BC_2YEAR>'
        || '<BC_10YEAR>3.75</BC_10YEAR><BC_30YEAR>4.5</BC_30YEAR>'
        || '</G_BC_CAT></LIST_G_BC_CAT></G_NEW_DATE>'
        || '</LIST_G_NEW_DATE></G_WEEK_OF_MONTH></LIST_G_WEEK_OF_MONTH></QR_BC_CM>','UTF8');
    FOR i IN 1..2 LOOP
        e:=gen_random_uuid();
        INSERT INTO investment_os_internal.br_control_execution_v1
            (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at,claimed_at)
        VALUES(e,p,t-(30+i)*interval '1 day',92000+i,encode(sha256(convert_to(e::text,'UTF8')),'hex'),
            t-interval '2 seconds',t+interval '2 minutes',t-interval '1 second');
        receipt:=jsonb_build_object('status','PASS','execution_id',e,'process_id',p,'source_url',u,
            'media_type','application/xml','body_bytes',octet_length(data),
            'body_sha256',encode(sha256(data),'hex'),'body_base64',replace(encode(data,'base64'),E'\n',''),
            'retrieved_at',to_char((t+i*interval '1 second') AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));
        INSERT INTO net._http_response VALUES(92000+i,200,false,NULL,t,receipt::text);
        out:=investment_os_internal.br_control_finalize_execution_v3(e);
        c:=(out->>'result_ref')::uuid;
        SELECT a.finished_at,a.claimed_at,a.request_id,a.result_ref,b.capture_id,b.control_request_id,
            b.response_sha256,b.response_hash_basis,b.retrieved_at,b.recorded_at
        INTO STRICT bound
        FROM investment_os_internal.br_control_execution_v1 a
        JOIN investment_os_internal.br_bronze_retrieval_event_v1 b ON b.execution_id=a.execution_id
        WHERE a.execution_id=e AND a.state='SUCCEEDED';
        report:=investment_os_internal.br_control_treasury_report_context_v1(bound.finished_at);
        IF out->>'status' IS DISTINCT FROM 'SUCCEEDED'
            OR bound.result_ref IS DISTINCT FROM bound.capture_id
            OR bound.request_id IS DISTINCT FROM bound.control_request_id
            OR bound.response_hash_basis IS DISTINCT FROM 'ORIGINAL_HTTP_BYTES'
            OR bound.response_sha256 IS DISTINCT FROM encode(sha256(data),'hex')
            OR bound.retrieved_at IS DISTINCT FROM t+i*interval '1 second'
            OR NOT (bound.claimed_at<=bound.retrieved_at AND bound.retrieved_at<=bound.recorded_at
                AND bound.recorded_at<=bound.finished_at)
            OR report->>'execution_id' IS DISTINCT FROM e::text
            OR report#>>'{context,capture_id}' IS DISTINCT FROM c::text
            OR report#>>'{context,capture_sha256}' IS DISTINCT FROM bound.response_sha256
            OR report->'included_in_mss' IS DISTINCT FROM 'false'::jsonb
            OR (report#>>'{context,metrics,0,value_pp}')::numeric IS DISTINCT FROM -0.25
            OR (report#>>'{context,metrics,1,value_pp}')::numeric IS DISTINCT FROM -0.52
        THEN RAISE EXCEPTION 'TREASURY_GOLD_EVENT_BINDING'; END IF;
        IF i=1 THEN
            first_id:=c;
            first_execution:=e;
            first_finished:=bound.finished_at;
            first_context:=report;
        ELSIF c IS DISTINCT FROM first_id OR e=first_execution
            OR first_context IS DISTINCT FROM
                investment_os_internal.br_control_treasury_report_context_v1(first_finished)
        THEN RAISE EXCEPTION 'TREASURY_GOLD_EVENT_REPLAY'; END IF;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1
        WHERE control_request_id IN (92001,92002))<>2
        OR (SELECT count(DISTINCT capture_id) FROM investment_os_internal.br_bronze_retrieval_event_v1
        WHERE control_request_id IN (92001,92002))<>1
    THEN RAISE EXCEPTION 'TREASURY_GOLD_EVENT_COUNTS'; END IF;
    RAISE NOTICE 'PASS: v3 -> two events / one capture -> Silver/H15 -> Gold -> exact report cutoff';
END;
$verify$;
