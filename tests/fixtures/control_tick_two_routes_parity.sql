-- Same registered entrypoint and real dispatcher/finalizer implementations, synthetic transport only.
DO $test$
DECLARE
    t timestamptz:=clock_timestamp();
    got jsonb;
    n uuid;
    edge uuid;
    queued bigint;
BEGIN
    DELETE FROM investment_os_internal.br_control_execution_v1;
    DELETE FROM net.mock_queue;
    DELETE FROM net._http_response;
    UPDATE public.ci_nbp_occurrence SET status='DUE';
    got:=investment_os_internal.br_control_tick_v1();
    IF got->>'status' IS DISTINCT FROM 'IDLE'
       OR got->>'treasury' IS DISTINCT FROM 'BLOCKED_CONFIGURATION'
       OR got->>'nbp' IS DISTINCT FROM 'BLOCKED_AUTHORIZATION'
       OR EXISTS(SELECT 1 FROM net.mock_queue)
    THEN RAISE EXCEPTION 'TICK_V2_DISABLED'; END IF;
    UPDATE vault.decrypted_secrets SET decrypted_secret=jsonb_set(
        jsonb_set(decrypted_secret::jsonb,'{approved}','true'::jsonb),
        '{enabled}','true'::jsonb)::text WHERE name='br_control_nbp_daily_route_v1';
    got:=investment_os_internal.br_control_tick_v1();
    n:=(got->>'execution_id')::uuid;
    IF got->>'status' IS DISTINCT FROM 'REQUESTED'
       OR got->>'process_id' IS DISTINCT FROM 'B.NBP.CAPTURE.001'
       OR (SELECT count(*) FROM net.mock_queue)<>2
    THEN RAISE EXCEPTION 'TICK_V2_FALLTHROUGH'; END IF;
    INSERT INTO investment_os_internal.br_control_execution_v1
        (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES('B.TREASURY.CAPTURE.001',t-interval '1 day',920001,repeat('e',64),
        t-interval '1 day',t-interval '1 day'+interval '2 minutes')
    RETURNING execution_id INTO edge;
    got:=investment_os_internal.br_control_tick_v1();
    IF got->>'process_id' IS DISTINCT FROM 'B.TREASURY.CAPTURE.001'
       OR got->>'status' IS DISTINCT FROM 'FAILED'
       OR NOT EXISTS(SELECT 1 FROM investment_os_internal.br_control_execution_v1
           WHERE execution_id=n AND state='REQUESTED')
    THEN RAISE EXCEPTION 'TICK_V2_OLDEST_PENDING'; END IF;
    got:=investment_os_internal.br_control_tick_v1();
    IF got->>'process_id' IS DISTINCT FROM 'B.NBP.CAPTURE.001'
       OR got->>'status' IS DISTINCT FROM 'PENDING'
       OR (SELECT count(*) FROM net.mock_queue)<>2
    THEN RAISE EXCEPTION 'TICK_V2_PAIR_PENDING'; END IF;
    BEGIN
        INSERT INTO investment_os_internal.br_control_execution_v1
            (process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
        VALUES('B.TREASURY.CAPTURE.001',t-interval '2 days',920002,repeat('f',64),
            t-interval '2 days',t-interval '2 days'+interval '2 minutes'),
            ('B.TREASURY.CAPTURE.001',t-interval '3 days',920003,repeat('a',64),
            t-interval '3 days',t-interval '3 days'+interval '2 minutes');
        PERFORM investment_os_internal.br_control_tick_v1();
        RAISE EXCEPTION USING ERRCODE='Z9019',MESSAGE='DUPLICATE_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'CONTROL_TICK_INVALID_PENDING' THEN RAISE; END IF;
    END;
    UPDATE vault.decrypted_secrets SET decrypted_secret=jsonb_set(
        decrypted_secret::jsonb,'{approved}','false'::jsonb)::text
    WHERE name='br_control_nbp_daily_route_v1';
    got:=investment_os_internal.br_control_tick_v1();
    IF got->>'status' IS DISTINCT FROM 'FAILED'
       OR got->>'process_id' IS DISTINCT FROM 'B.NBP.CAPTURE.001'
       OR got->>'reason' IS DISTINCT FROM 'AUTHORIZATION_REVOKED'
       OR (SELECT count(*) FROM net.mock_queue)<>2
    THEN RAISE EXCEPTION 'TICK_V2_REVOKED'; END IF;
    IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
       AND has_function_privilege(oid,'investment_os_internal.br_control_tick_v1()','EXECUTE'))
    THEN RAISE EXCEPTION 'TICK_V2_ACL'; END IF;
    SELECT count(*) INTO queued FROM net.mock_queue;
    got:=investment_os_internal.br_control_tick_v1();
    IF got->>'status' IS DISTINCT FROM 'IDLE' OR (SELECT count(*) FROM net.mock_queue)<>queued
    THEN RAISE EXCEPTION 'TICK_V2_REPLAY'; END IF;
END
$test$;
