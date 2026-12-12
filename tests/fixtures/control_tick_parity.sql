-- Actual shared entrypoint over existing isolated synthetic transport dependencies.
DO $test$
DECLARE
    p text := 'B.TREASURY.CAPTURE.001';
    route text := 'br_control_treasury_route_v1';
    jwt text := 'synthetic.' || rtrim(translate(encode(convert_to('{"role":"anon"}','UTF8'),'base64'),
        '+/','-_'),'=') || '.synthetic';
    cfg jsonb;
    out jsonb;
    eid uuid;
    q net.mock_queue%ROWTYPE;
    sig text := 'investment_os_internal.br_control_tick_v1()';
    t timestamptz := statement_timestamp()-interval '1 day';
BEGIN
    IF investment_os_internal.br_control_tick_v1()->>'status' IS DISTINCT FROM 'BLOCKED_CONFIGURATION'
    THEN RAISE EXCEPTION 'TICK_NO_ROUTE'; END IF;
    cfg := jsonb_build_object('process_id',p,'source_profile','US_TREASURY_STATIC',
        'approved',true,'enabled',false,'project_url','https://abcdefghijklmnopqrst.supabase.co',
        'anon_jwt',jwt,'due_hour_utc',0);
    INSERT INTO vault.decrypted_secrets VALUES (route,cfg::text);
    IF investment_os_internal.br_control_tick_v1()->>'status' IS DISTINCT FROM 'BLOCKED_AUTHORIZATION'
       OR EXISTS (SELECT 1 FROM net.mock_queue)
    THEN RAISE EXCEPTION 'TICK_DISABLED'; END IF;
    cfg := jsonb_set(cfg,'{enabled}','true');
    UPDATE vault.decrypted_secrets SET decrypted_secret=cfg::text WHERE name=route;
    out := investment_os_internal.br_control_tick_v1();
    IF out->>'status' IS DISTINCT FROM 'REQUESTED' THEN RAISE EXCEPTION 'TICK_DISPATCH'; END IF;
    eid := (out->>'execution_id')::uuid;
    SELECT * INTO STRICT q FROM net.mock_queue;
    IF investment_os_internal.br_control_tick_v1()->>'status' IS DISTINCT FROM 'PENDING'
       OR (SELECT count(*) FROM net.mock_queue) <> 1
    THEN RAISE EXCEPTION 'TICK_PENDING_FIRST'; END IF;
    -- Disable dispatch, but keep permission to complete already authorized attempts.
    UPDATE vault.decrypted_secrets SET decrypted_secret=jsonb_set(cfg,'{enabled}','false')::text
    WHERE name=route;
    IF investment_os_internal.br_control_tick_v1()->>'status' IS DISTINCT FROM 'PENDING'
    THEN RAISE EXCEPTION 'TICK_DISABLED_PENDING'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=jsonb_set(cfg,'{approved}','false')::text
    WHERE name=route;
    out := investment_os_internal.br_control_tick_v1();
    IF out->>'status' IS DISTINCT FROM 'FAILED' OR out->>'reason' IS DISTINCT FROM 'AUTHORIZATION_REVOKED'
       OR (SELECT count(*) FROM net.mock_queue) <> 1
    THEN RAISE EXCEPTION 'TICK_REVOKED'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=cfg::text WHERE name=route;
    IF investment_os_internal.br_control_tick_v1()->>'status' IS DISTINCT FROM 'SLOT_USED'
    THEN RAISE EXCEPTION 'TICK_SLOT_REPLAY'; END IF;
    -- A stale pending attempt is finalized as failed before any new enqueue.
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES (p,t,90001,repeat('e',64),t,t+interval '2 minutes');
    -- Multiple pending rows indicate a broken invariant; no dispatch or finalization.
    BEGIN
        INSERT INTO investment_os_internal.br_control_execution_v1
            (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
        VALUES (p,t-interval '1 day',90002,repeat('f',64),t,t+interval '2 minutes');
        PERFORM investment_os_internal.br_control_tick_v1();
        RAISE EXCEPTION USING ERRCODE='Z9019',MESSAGE='TICK_MULTIPLE_PENDING_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM <> 'CONTROL_TICK_MULTIPLE_PENDING' THEN RAISE; END IF;
    END;
    IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1 WHERE request_id=90002)
       OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
           WHERE request_id=90001 AND state='REQUESTED')
    THEN RAISE EXCEPTION 'TICK_MULTIPLE_PENDING_MUTATION'; END IF;
    out := investment_os_internal.br_control_tick_v1();
    IF out->>'status' IS DISTINCT FROM 'FAILED' OR out->>'reason' IS DISTINCT FROM 'RESPONSE_EXPIRED'
       OR (SELECT count(*) FROM net.mock_queue) <> 1
    THEN RAISE EXCEPTION 'TICK_EXPIRED'; END IF;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_function_privilege(r,sig,'EXECUTE'))
    THEN RAISE EXCEPTION 'TICK_ACL'; END IF;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=eid OR request_id=90001;
    DELETE FROM net.mock_queue WHERE id=q.id;
    DELETE FROM vault.decrypted_secrets WHERE name=route;
END;
$test$;
