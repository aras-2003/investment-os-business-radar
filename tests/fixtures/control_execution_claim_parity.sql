-- All tokens and execution identities in this test are synthetic.
DO $test$
DECLARE
    t timestamptz := clock_timestamp();
    token text := repeat('a',64);
    aid uuid := gen_random_uuid();
    expired_id uuid := gen_random_uuid();
    p text := 'B.TEST.CAPTURE.001';
    signature text := 'investment_os_internal.br_control_claim_execution_v1(uuid,text,text)';
BEGIN
    INSERT INTO investment_os_internal.br_control_execution_v1
        (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES (aid,p,t,1001,encode(sha256(convert_to(token,'UTF8')),'hex'),t,t+interval '2 minutes');
    INSERT INTO investment_os_internal.br_control_execution_v1
        (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
    VALUES (expired_id,p,t-interval '1 day',1002,
        encode(sha256(convert_to(repeat('b',64),'UTF8')),'hex'),
        t-interval '1 day',t-interval '1 day'+interval '2 minutes');
    IF investment_os_internal.br_control_claim_execution_v1(aid,p,repeat('c',64))
       OR investment_os_internal.br_control_claim_execution_v1(aid,'B.TEST.CAPTURE.002',token)
       OR investment_os_internal.br_control_claim_execution_v1(gen_random_uuid(),p,token)
       OR investment_os_internal.br_control_claim_execution_v1(aid,p,NULL)
       OR investment_os_internal.br_control_claim_execution_v1(aid,p,repeat('a',65))
       OR investment_os_internal.br_control_claim_execution_v1(expired_id,p,repeat('b',64))
    THEN RAISE EXCEPTION 'CLAIM_INVALID_ACCEPTED'; END IF;
    IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
        WHERE execution_id IN (aid,expired_id) AND claimed_at IS NOT NULL)
    THEN RAISE EXCEPTION 'CLAIM_INVALID_WRITE'; END IF;
    BEGIN
        IF NOT investment_os_internal.br_control_claim_execution_v1(aid,p,token)
        THEN RAISE EXCEPTION 'CLAIM_INITIAL'; END IF;
        RAISE EXCEPTION USING ERRCODE='Z9009',MESSAGE='EXPECTED_ROLLBACK';
    EXCEPTION WHEN SQLSTATE 'Z9009' THEN NULL;
    END;
    IF NOT investment_os_internal.br_control_claim_execution_v1(aid,p,token)
       OR investment_os_internal.br_control_claim_execution_v1(aid,p,token)
    THEN RAISE EXCEPTION 'CLAIM_REPLAY'; END IF;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='FAILED',finished_at=clock_timestamp(),reason='AUTHORIZATION_REVOKED'
    WHERE execution_id=expired_id;
    IF investment_os_internal.br_control_claim_execution_v1(expired_id,p,repeat('b',64))
       OR has_function_privilege('anon',signature,'EXECUTE')
       OR has_function_privilege('authenticated',signature,'EXECUTE')
       OR has_function_privilege('service_role',signature,'EXECUTE')
    THEN RAISE EXCEPTION 'CLAIM_TERMINAL_OR_ACL'; END IF;
    DELETE FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id IN (aid,expired_id);
END;
$test$;
