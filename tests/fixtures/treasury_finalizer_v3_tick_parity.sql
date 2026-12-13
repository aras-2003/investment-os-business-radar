-- Disposable routing regression only: no actual NBP/BLS business logic or network.
CREATE FUNCTION investment_os_internal.br_control_finish_nbp_pair_v1(uuid)
RETURNS jsonb LANGUAGE sql AS $mock$
    SELECT jsonb_build_object('status', 'MOCK_NBP_FINISH', 'execution_id', $1)
$mock$;
CREATE FUNCTION investment_os_internal.br_control_finish_bls_single_v1(uuid)
RETURNS jsonb LANGUAGE sql AS $mock$
    SELECT jsonb_build_object('status', 'MOCK_BLS_FINISH', 'execution_id', $1)
$mock$;
CREATE TABLE investment_os_internal.p05_dispatch_mock (
    process_id text PRIMARY KEY, status text NOT NULL
);
INSERT INTO investment_os_internal.p05_dispatch_mock VALUES
    ('B.TREASURY.CAPTURE.001','NOT_DUE'),
    ('B.NBP.CAPTURE.001','NO_DUE_OCCURRENCE'),
    ('B.BLS.CAPTURE.001','NO_DUE_OCCURRENCE');
CREATE FUNCTION investment_os_internal.br_control_dispatch_execution_v1(text)
RETURNS jsonb LANGUAGE sql AS $mock$
    SELECT jsonb_build_object('status', status)
    FROM investment_os_internal.p05_dispatch_mock
    WHERE process_id = $1
$mock$;
CREATE FUNCTION investment_os_internal.br_control_dispatch_nbp_pair_v1()
RETURNS jsonb LANGUAGE sql AS $mock$
    SELECT jsonb_build_object('status', status)
    FROM investment_os_internal.p05_dispatch_mock
    WHERE process_id = 'B.NBP.CAPTURE.001'
$mock$;
CREATE FUNCTION investment_os_internal.br_control_dispatch_bls_single_v1()
RETURNS jsonb LANGUAGE sql AS $mock$
    SELECT jsonb_build_object('status', status)
    FROM investment_os_internal.p05_dispatch_mock
    WHERE process_id = 'B.BLS.CAPTURE.001'
$mock$;
DO $verify$
DECLARE
    t timestamptz:=statement_timestamp()-interval '10 seconds';
    p text:='B.TREASURY.CAPTURE.001';
    u text:='https://home.treasury.gov/sites/default/files/interest-rates/yield.xml';
    data bytea;
    receipt jsonb;
    e uuid;
    c uuid;
    a uuid;
    b uuid;
    result jsonb;
BEGIN
    INSERT INTO vault.decrypted_secrets VALUES ('br_control_treasury_route_v1',
        jsonb_build_object('process_id',p,'source_profile','US_TREASURY_STATIC','approved',true)::text);
    data:=convert_to('<QR_BC_CM><LIST_G_WEEK_OF_MONTH><G_WEEK_OF_MONTH><LIST_G_NEW_DATE>'
        || '<G_NEW_DATE><BID_CURVE_DATE>' || upper(to_char((t AT TIME ZONE 'UTC')::date,'DD-MON-YY'))
        || '</BID_CURVE_DATE><LIST_G_BC_CAT><G_BC_CAT><BC_3MONTH>4.27</BC_3MONTH><BC_2YEAR>4.0</BC_2YEAR>'
        || '<BC_10YEAR>3.75</BC_10YEAR><BC_30YEAR>4.5</BC_30YEAR>'
        || '</G_BC_CAT></LIST_G_BC_CAT></G_NEW_DATE>'
        || '</LIST_G_NEW_DATE></G_WEEK_OF_MONTH></LIST_G_WEEK_OF_MONTH></QR_BC_CM>','UTF8');
    e:=gen_random_uuid();
    INSERT INTO investment_os_internal.br_control_execution_v1
        (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at,claimed_at)
    VALUES(e,p,t-interval '1 day',93001,encode(sha256(convert_to(e::text,'UTF8')),'hex'),
        t-interval '2 seconds',t+interval '2 minutes',t-interval '1 second');
    result:=investment_os_internal.br_control_tick_v1();
    IF result->>'status' IS DISTINCT FROM 'PENDING'
        OR result->>'process_id' IS DISTINCT FROM p
    THEN RAISE EXCEPTION 'P05_TICK_PENDING'; END IF;
    receipt:=jsonb_build_object('status','PASS','execution_id',e,'process_id',p,'source_url',u,
        'media_type','application/xml','body_bytes',octet_length(data),
        'body_sha256',encode(sha256(data),'hex'),'body_base64',replace(encode(data,'base64'),E'\n',''),
        'retrieved_at',to_char(t AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));
    INSERT INTO net._http_response VALUES(93001,200,false,NULL,t,receipt::text);
    result:=investment_os_internal.br_control_tick_v1();
    c:=(result->>'result_ref')::uuid;
    IF result->>'status' IS DISTINCT FROM 'SUCCEEDED'
        OR result->>'process_id' IS DISTINCT FROM p
        OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1
            WHERE execution_id=e AND capture_id=c AND control_request_id=93001
            AND response_sha256=encode(sha256(data),'hex'))
    THEN RAISE EXCEPTION 'P05_TICK_TREASURY_V3'; END IF;
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,secondary_request_id,transport_kind,response_role,
        secondary_response_role,expected_date,occurrence_id,requested_at,expires_at)
    VALUES('B.NBP.CAPTURE.001',t-interval '1 day',93002,93003,'DIRECT_PAIR','API',
        'HTML',DATE '2024-01-02',1,t-interval '2 seconds',t+interval '2 minutes')
    RETURNING execution_id INTO a;
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,transport_kind,response_role,expected_date,
        occurrence_ids,expected_period,release_reference,requested_at,expires_at)
    VALUES('B.BLS.CAPTURE.001',t-interval '1 day',93004,'DIRECT_SINGLE','API',
        DATE '2024-02-02',ARRAY[1,2,3]::bigint[],DATE '2024-01-31','mock',
        t-interval '1 second',t+interval '2 minutes') RETURNING execution_id INTO b;
    result:=investment_os_internal.br_control_tick_v1();
    IF result->>'status' IS DISTINCT FROM 'MOCK_NBP_FINISH'
        OR result->>'execution_id' IS DISTINCT FROM a::text
    THEN RAISE EXCEPTION 'P05_TICK_NBP_BRANCH'; END IF;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='FAILED',finished_at=clock_timestamp(),reason='RESPONSE_INVALID' WHERE execution_id=a;
    result:=investment_os_internal.br_control_tick_v1();
    IF result->>'status' IS DISTINCT FROM 'MOCK_BLS_FINISH'
        OR result->>'execution_id' IS DISTINCT FROM b::text
    THEN RAISE EXCEPTION 'P05_TICK_BLS_BRANCH'; END IF;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='FAILED',finished_at=clock_timestamp(),reason='RESPONSE_INVALID' WHERE execution_id=b;
    result:=investment_os_internal.br_control_tick_v1();
    IF result->>'status' IS DISTINCT FROM 'IDLE'
    THEN RAISE EXCEPTION 'P05_TICK_IDLE'; END IF;
    UPDATE investment_os_internal.p05_dispatch_mock SET status='MOCK_DISPATCH';
    result:=investment_os_internal.br_control_tick_v1();
    IF result->>'process_id' IS DISTINCT FROM p THEN RAISE EXCEPTION 'P05_TICK_ORDER_T'; END IF;
    UPDATE investment_os_internal.p05_dispatch_mock SET status='NOT_DUE' WHERE process_id=p;
    result:=investment_os_internal.br_control_tick_v1();
    IF result->>'process_id' IS DISTINCT FROM 'B.NBP.CAPTURE.001'
    THEN RAISE EXCEPTION 'P05_TICK_ORDER_N'; END IF;
    UPDATE investment_os_internal.p05_dispatch_mock SET status='NO_DUE_OCCURRENCE'
        WHERE process_id='B.NBP.CAPTURE.001';
    result:=investment_os_internal.br_control_tick_v1();
    IF result->>'process_id' IS DISTINCT FROM 'B.BLS.CAPTURE.001'
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>1
        OR (SELECT count(*) FROM net.mock_queue)<>0
    THEN RAISE EXCEPTION 'P05_TICK_ORDER_B'; END IF;
    RAISE NOTICE 'PASS: v3 Treasury pending/success, NBP/BLS routing, dispatch priority, idle';
END;
$verify$;
