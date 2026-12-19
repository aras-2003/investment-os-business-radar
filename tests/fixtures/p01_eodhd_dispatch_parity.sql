-- Synthetic queue; roll back this dispatch scenario before the known receipt seed.
SAVEPOINT dispatch_case;
DO $dispatch$
DECLARE
    t timestamptz := (((clock_timestamp() AT TIME ZONE 'Europe/Warsaw')::date-1)
        +time '09:00') AT TIME ZONE 'Europe/Warsaw';
    url text := 'https://' || repeat('x',20) || '.supabase.co';
    jwt text;
    cfg jsonb;
    route_cfg text;
    r jsonb;
    q record;
    e record;
    p text;
BEGIN
    IF investment_os_internal.br_eodhd_plan_iuit_slot_v1('2026-03-29 05:59:00+00')->>'status'
        IS DISTINCT FROM 'NOT_DUE'
        OR (investment_os_internal.br_eodhd_plan_iuit_slot_v1('2026-03-29 06:00:00+00')
            ->>'slot_at')::timestamptz IS DISTINCT FROM '2026-03-29 06:00:00+00'::timestamptz
        OR (investment_os_internal.br_eodhd_plan_iuit_slot_v1('2026-10-25 07:00:00+00')
            ->>'slot_at')::timestamptz IS DISTINCT FROM '2026-10-25 07:00:00+00'::timestamptz
        THEN RAISE EXCEPTION 'IUIT_WARSAW_SLOT'; END IF;
    FOREACH p IN ARRAY ARRAY['B.TREASURY.CAPTURE.001','B.NBP.CAPTURE.001','B.BLS.CAPTURE.001'] LOOP
        UPDATE investment_os_internal.p01_dispatch_mock SET status='MOCK_REQUESTED' WHERE process_id=p;
        r:=investment_os_internal.br_control_tick_v1();
        IF r->>'status' IS DISTINCT FROM 'MOCK_REQUESTED' OR r->>'process_id' IS DISTINCT FROM p
            THEN RAISE EXCEPTION 'IUIT_SHARED_PRIORITY'; END IF;
        UPDATE investment_os_internal.p01_dispatch_mock SET status='NOT_DUE' WHERE process_id=p
            AND p='B.TREASURY.CAPTURE.001';
        UPDATE investment_os_internal.p01_dispatch_mock SET status='NO_DUE_OCCURRENCE'
            WHERE process_id=p AND p<>'B.TREASURY.CAPTURE.001';
    END LOOP;
    r:=investment_os_internal.br_eodhd_dispatch_iuit_v1(t);
    IF r->>'status' IS DISTINCT FROM 'BLOCKED_CONFIGURATION' THEN RAISE EXCEPTION 'IUIT_ABSENT_CFG'; END IF;
    SELECT decrypted_secret INTO STRICT route_cfg FROM vault.decrypted_secrets
        WHERE name='br_control_eodhd_route_iuit_v1';
    UPDATE vault.decrypted_secrets SET decrypted_secret=(route_cfg::jsonb||'{"approved":false}')::text
        WHERE name='br_control_eodhd_route_iuit_v1';
    IF investment_os_internal.br_eodhd_dispatch_iuit_v1(t)->>'status'
        IS DISTINCT FROM 'BLOCKED_AUTHORIZATION' THEN RAISE EXCEPTION 'IUIT_REVOKED'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=route_cfg WHERE name='br_control_eodhd_route_iuit_v1';
    jwt:='e30.'||translate(replace(encode(convert_to(
        jsonb_build_object('role','anon','ref',repeat('x',20),'exp',4102444800)::text,'UTF8'),
        'base64'),chr(10),''),'+/=','-_')||'.synthetic';
    cfg:=jsonb_build_object('process_id','B.EODHD.IUIT.001','approved',true,'enabled',true,
        'project_url',url,'anon_jwt',jwt);
    INSERT INTO vault.decrypted_secrets VALUES('br_control_eodhd_wake_iuit_v1',(cfg||'{"enabled":false}')::text);
    IF investment_os_internal.br_eodhd_dispatch_iuit_v1(t)->>'status'
        IS DISTINCT FROM 'BLOCKED_CONFIGURATION' THEN RAISE EXCEPTION 'IUIT_DISABLED'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=(cfg||'{"extra":"forbidden"}')::text
        WHERE name='br_control_eodhd_wake_iuit_v1';
    IF investment_os_internal.br_eodhd_dispatch_iuit_v1(t)->>'status'
        IS DISTINCT FROM 'BLOCKED_CONFIGURATION' THEN RAISE EXCEPTION 'IUIT_EXTRA_KEY'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=(cfg||jsonb_build_object('anon_jwt',
        'e30.'||translate(replace(encode(convert_to(jsonb_build_object('role','service_role',
        'ref',repeat('x',20),'exp',4102444800)::text,'UTF8'),'base64'),chr(10),''),'+/=','-_')
        ||'.synthetic'))::text WHERE name='br_control_eodhd_wake_iuit_v1';
    IF investment_os_internal.br_eodhd_dispatch_iuit_v1(t)->>'status'
        IS DISTINCT FROM 'BLOCKED_CONFIGURATION' THEN RAISE EXCEPTION 'IUIT_PRIVILEGED_JWT'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=(cfg||jsonb_build_object(
        'project_url','https://'||repeat('y',20)||'.supabase.co'))::text
        WHERE name='br_control_eodhd_wake_iuit_v1';
    IF investment_os_internal.br_eodhd_dispatch_iuit_v1(t)->>'status'
        IS DISTINCT FROM 'BLOCKED_CONFIGURATION' THEN RAISE EXCEPTION 'IUIT_PROJECT_BINDING'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=cfg::text WHERE name='br_control_eodhd_wake_iuit_v1';
    INSERT INTO investment_os_internal.eodhd_quota_daily VALUES((t AT TIME ZONE 'UTC')::date,19);
    IF investment_os_internal.br_eodhd_dispatch_iuit_v1(t)->>'status'
        IS DISTINCT FROM 'DAILY_REQUEST_CAP' THEN RAISE EXCEPTION 'IUIT_QUOTA'; END IF;
    IF EXISTS(SELECT 1 FROM net.mock_queue) THEN RAISE EXCEPTION 'IUIT_DENIAL_ENQUEUE'; END IF;
    UPDATE investment_os_internal.eodhd_quota_daily SET reserved_calls=18;
    r:=investment_os_internal.br_eodhd_dispatch_iuit_v1(t);
    IF r->>'status' IS DISTINCT FROM 'REQUESTED' THEN RAISE EXCEPTION 'IUIT_DISPATCH'; END IF;
    SELECT * INTO STRICT q FROM net.mock_queue;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1;
    IF q.url<>url||'/functions/v1/br-eodhd-worker-v1' OR q.timeout_ms<>90000
        OR q.body->>'operation' IS DISTINCT FROM 'wake_claimed_capture'
        OR q.body-ARRAY['operation','execution_id','claim_token']<>'{}'::jsonb
        OR q.body->>'execution_id' IS DISTINCT FROM e.execution_id::text
        OR encode(sha256(convert_to(q.body->>'claim_token','UTF8')),'hex')<>e.claim_sha256
        OR q.headers IS DISTINCT FROM jsonb_build_object('Content-Type','application/json',
            'Authorization','Bearer '||jwt,'apikey',jwt)
        OR q.id<>e.request_id OR e.expires_at-e.requested_at<>interval '2 minutes'
        OR (SELECT reserved_calls FROM investment_os_internal.eodhd_quota_daily)<>18
        THEN RAISE EXCEPTION 'IUIT_WAKE_BOUNDARY'; END IF;
    IF investment_os_internal.br_eodhd_dispatch_iuit_v1(t)->>'status'
        IS DISTINCT FROM 'PENDING' THEN RAISE EXCEPTION 'IUIT_PENDING'; END IF;
    INSERT INTO net._http_response VALUES(q.id,t,200,false,NULL,'{"status":"SUCCEEDED"}');
    r:=investment_os_internal.br_control_tick_v1();
    IF r->>'status' IS DISTINCT FROM 'FAILED' OR r->>'reason' IS DISTINCT FROM 'RESPONSE_EXPIRED'
        OR r->>'process_id' IS DISTINCT FROM 'B.EODHD.IUIT.001'
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1)
        THEN RAISE EXCEPTION 'IUIT_QUEUE_NOT_EVIDENCE'; END IF;
    IF investment_os_internal.br_eodhd_dispatch_iuit_v1(t)->>'status'
        IS DISTINCT FROM 'SLOT_USED' OR (SELECT count(*) FROM net.mock_queue)<>1
        THEN RAISE EXCEPTION 'IUIT_NO_RETRY'; END IF;
    t:=clock_timestamp();
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES('B.EODHD.IUIT.001',t,91001,repeat('c',64),t,t+interval '2 minutes');
    INSERT INTO net._http_response VALUES(91001,t,200,false,NULL,'{"status":"SUCCEEDED"}');
    r:=investment_os_internal.br_control_tick_v1();
    IF r->>'status' IS DISTINCT FROM 'PENDING' OR r->>'process_id' IS DISTINCT FROM 'B.EODHD.IUIT.001'
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1)
        THEN RAISE EXCEPTION 'IUIT_PENDING_QUEUE_FORGERY'; END IF;
    BEGIN
        INSERT INTO investment_os_internal.br_control_execution_v1
            (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
        VALUES('B.EODHD.EMIM.001',t,91002,repeat('d',64),t,t+interval '2 minutes');
        PERFORM investment_os_internal.br_control_tick_v1();
        RAISE EXCEPTION 'IUIT_UNADMITTED_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'CONTROL_TICK_INVALID_PENDING' THEN RAISE; END IF;
    END;
    IF EXISTS(
        SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) AS roles(role_name)
        CROSS JOIN unnest(ARRAY[
            'investment_os_internal.br_eodhd_plan_iuit_slot_v1(timestamptz)',
            'investment_os_internal.br_eodhd_dispatch_iuit_v1(timestamptz)',
            'investment_os_internal.br_eodhd_reconcile_iuit_v1(timestamptz)',
            'investment_os_internal.br_control_tick_v1()']) f
        WHERE has_function_privilege(roles.role_name,f,'EXECUTE')
    ) THEN RAISE EXCEPTION 'IUIT_ROUTING_ACL'; END IF;
END;
$dispatch$;
ROLLBACK TO SAVEPOINT dispatch_case;
-- DIRECT_RECEIPT_SEED
DO $reconcile$
DECLARE
    r jsonb;
    t timestamptz:=clock_timestamp();
    cfg text;
BEGIN
    SELECT decrypted_secret INTO STRICT cfg FROM vault.decrypted_secrets
        WHERE name='br_control_eodhd_route_iuit_v1';
    UPDATE vault.decrypted_secrets SET decrypted_secret=(cfg::jsonb||'{"approved":false}')::text
        WHERE name='br_control_eodhd_route_iuit_v1';
    IF investment_os_internal.br_eodhd_reconcile_iuit_v1(t)->>'status'
        IS DISTINCT FROM 'BLOCKED_AUTHORIZATION' THEN RAISE EXCEPTION 'IUIT_RECONCILE_REVOKED'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=cfg WHERE name='br_control_eodhd_route_iuit_v1';
    IF investment_os_internal.br_eodhd_reconcile_iuit_v1(t)->>'status'
        IS DISTINCT FROM 'BLOCKED_SILVER'
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_eodhd_current_result_v1)
        THEN RAISE EXCEPTION 'IUIT_RECONCILE_ROLLBACK'; END IF;
    UPDATE investment_os_internal.p01_publish_mode SET mode='PASS';
    FOR attempt IN 1..2 LOOP
        r:=investment_os_internal.br_eodhd_reconcile_iuit_v1(t);
        IF r->>'status' IS DISTINCT FROM 'VERIFIED_WRITTEN' THEN RAISE EXCEPTION 'IUIT_RECONCILE'; END IF;
    END LOOP;
    IF investment_os_internal.br_eodhd_reconcile_iuit_v1(t)->>'status' IS DISTINCT FROM 'IDLE'
        OR (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1)<>2
        OR EXISTS(SELECT 1 FROM net.mock_queue)
        THEN RAISE EXCEPTION 'IUIT_RECONCILE_REPLAY'; END IF;
END;
$reconcile$;
