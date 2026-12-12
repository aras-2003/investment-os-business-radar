-- Real dispatcher and claim with synthetic private configuration and transactional queue.
DO $test$
DECLARE
    p text := 'B.TREASURY.CAPTURE.001';
    route text := 'br_control_treasury_route_v1';
    cfg jsonb;
    out jsonb;
    eid uuid;
    q net.mock_queue%ROWTYPE;
    tok text;
    jwt text;
    signature text := 'investment_os_internal.br_control_dispatch_execution_v1(text)';
BEGIN
    IF investment_os_internal.br_control_dispatch_execution_v1(p)->>'status'
        IS DISTINCT FROM 'BLOCKED_CONFIGURATION'
       OR investment_os_internal.br_control_dispatch_execution_v1('B.UNKNOWN.CAPTURE.001')->>'status'
        IS DISTINCT FROM 'UNKNOWN_PROCESS'
    THEN RAISE EXCEPTION 'DISPATCH_MISSING_AUTHORITY'; END IF;
    jwt := 'synthetic.' || rtrim(translate(encode(convert_to('{"role":"anon"}','UTF8'),'base64'),'+/','-_'),'=')
        || '.synthetic';
    cfg := jsonb_build_object('process_id',p,'source_profile','US_TREASURY_STATIC',
        'approved',false,'enabled',true,'project_url','https://abcdefghijklmnopqrst.supabase.co',
        'anon_jwt',jwt,'due_hour_utc',0);
    INSERT INTO vault.decrypted_secrets VALUES (route,cfg::text);
    IF investment_os_internal.br_control_dispatch_execution_v1(p)->>'status'
        IS DISTINCT FROM 'BLOCKED_AUTHORIZATION'
    THEN RAISE EXCEPTION 'DISPATCH_UNAPPROVED'; END IF;
    cfg := jsonb_set(cfg,'{approved}','true');
    UPDATE vault.decrypted_secrets
    SET decrypted_secret=jsonb_set(cfg,'{project_url}', '"https://example.invalid"')::text WHERE name=route;
    IF investment_os_internal.br_control_dispatch_execution_v1(p)->>'status'
        IS DISTINCT FROM 'BLOCKED_CONFIGURATION' THEN RAISE EXCEPTION 'DISPATCH_BAD_URL'; END IF;
    UPDATE vault.decrypted_secrets
    SET decrypted_secret=jsonb_set(cfg,'{anon_jwt}',to_jsonb(
        'synthetic.' || rtrim(translate(encode(convert_to('{"role":"service_role"}','UTF8'),'base64'),'+/','-_'),'=')
        || '.synthetic'))::text WHERE name=route;
    IF investment_os_internal.br_control_dispatch_execution_v1(p)->>'status'
        IS DISTINCT FROM 'BLOCKED_CONFIGURATION' THEN RAISE EXCEPTION 'DISPATCH_PRIVILEGED_JWT'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=cfg::text WHERE name=route;
    BEGIN
        out := investment_os_internal.br_control_dispatch_execution_v1(p);
        IF out->>'status' IS DISTINCT FROM 'REQUESTED'
        THEN RAISE EXCEPTION 'DISPATCH_FIRST'; END IF;
        RAISE EXCEPTION USING ERRCODE='Z9012',MESSAGE='EXPECTED_ROLLBACK';
    EXCEPTION WHEN SQLSTATE 'Z9012' THEN NULL;
    END;
    IF EXISTS (SELECT 1 FROM net.mock_queue)
       OR EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1)
    THEN RAISE EXCEPTION 'DISPATCH_ATOMIC_ROLLBACK'; END IF;
    out := investment_os_internal.br_control_dispatch_execution_v1(p);
    IF out->>'status' IS DISTINCT FROM 'REQUESTED' THEN RAISE EXCEPTION 'DISPATCH_SECOND'; END IF;
    eid := (out->>'execution_id')::uuid;
    SELECT * INTO STRICT q FROM net.mock_queue;
    tok := q.headers->>'x-br-claim-token';
    IF q.url IS DISTINCT FROM 'https://abcdefghijklmnopqrst.supabase.co/functions/v1/br-treasury-worker-v1'
       OR q.body IS DISTINCT FROM jsonb_build_object('execution_id',eid,'process_id',p)
       OR q.params <> '{}'::jsonb OR q.timeout_ms <> 20000
       OR q.headers->>'Authorization' IS DISTINCT FROM 'Bearer ' || jwt
       OR tok IS NULL OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
           WHERE execution_id=eid AND request_id=q.id AND claim_sha256=encode(sha256(convert_to(tok,'UTF8')),'hex'))
    THEN RAISE EXCEPTION 'DISPATCH_BINDING'; END IF;
    IF NOT investment_os_internal.br_control_claim_execution_v1(eid,p,tok)
    THEN RAISE EXCEPTION 'DISPATCH_CLAIM'; END IF;
    IF investment_os_internal.br_control_claim_execution_v1(eid,p,tok)
    THEN RAISE EXCEPTION 'DISPATCH_CLAIM_REPLAY'; END IF;
    IF investment_os_internal.br_control_dispatch_execution_v1(p)->>'status' IS DISTINCT FROM 'FINALIZE'
       OR (SELECT count(*) FROM net.mock_queue) <> 1
    THEN RAISE EXCEPTION 'DISPATCH_PENDING'; END IF;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='FAILED',finished_at=clock_timestamp(),reason='ADAPTER_REJECTED' WHERE execution_id=eid;
    IF investment_os_internal.br_control_dispatch_execution_v1(p)->>'status' IS DISTINCT FROM 'SLOT_USED'
       OR (SELECT count(*) FROM net.mock_queue) <> 1
       OR has_function_privilege('anon',signature,'EXECUTE')
       OR has_function_privilege('authenticated',signature,'EXECUTE')
       OR has_function_privilege('service_role',signature,'EXECUTE')
    THEN RAISE EXCEPTION 'DISPATCH_SLOT_OR_ACL'; END IF;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=eid;
    DELETE FROM net.mock_queue WHERE id=q.id;
    DELETE FROM vault.decrypted_secrets WHERE name=route;
END;
$test$;
