-- Synthetic trusted receipt evidence, no provider request or live transport.
DO $test$
DECLARE
    t timestamptz:=statement_timestamp()-interval '10 seconds';
    p text:='B.TREASURY.CAPTURE.001';
    u text:='https://home.treasury.gov/sites/default/files/interest-rates/yield.xml';
    data bytea;
    receipt jsonb;
    cfg jsonb;
    e uuid;
    c uuid;
    first_id uuid;
    other_id uuid;
    changed_data bytea;
    out jsonb;
    i int;
    baseline int;
    prior_events int;
    sig text:='investment_os_internal.br_control_finalize_execution_v3(uuid)';
BEGIN
    SELECT count(*) INTO baseline FROM investment_os_internal.br_bronze_capture_v1;
    SELECT count(*) INTO prior_events FROM investment_os_internal.br_bronze_retrieval_event_v1;
    cfg:=jsonb_build_object('process_id',p,'source_profile','US_TREASURY_STATIC','approved',true);
    INSERT INTO vault.decrypted_secrets VALUES ('br_control_treasury_route_v1',cfg::text);
    data:=convert_to('<QR_BC_CM><LIST_G_WEEK_OF_MONTH><G_WEEK_OF_MONTH><LIST_G_NEW_DATE>'
        || '<G_NEW_DATE><BID_CURVE_DATE>' || upper(to_char((t AT TIME ZONE 'UTC')::date,'DD-MON-YY'))
        || '</BID_CURVE_DATE><LIST_G_BC_CAT><G_BC_CAT><BC_3MONTH>4.25</BC_3MONTH><BC_2YEAR>4.0</BC_2YEAR>'
        || '<BC_10YEAR>3.75</BC_10YEAR><BC_30YEAR>4.5</BC_30YEAR>'
        || '</G_BC_CAT></LIST_G_BC_CAT></G_NEW_DATE>'
        || '</LIST_G_NEW_DATE></G_WEEK_OF_MONTH></LIST_G_WEEK_OF_MONTH></QR_BC_CM>','UTF8');
    FOR i IN 1..4 LOOP
        e:=gen_random_uuid();
        INSERT INTO investment_os_internal.br_control_execution_v1
            (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at,claimed_at)
        VALUES(e,p,t-i*interval '1 day',91000+i,encode(sha256(convert_to(e::text,'UTF8')),'hex'),
            t-interval '2 seconds',t+interval '2 minutes',t-interval '1 second');
        receipt:=jsonb_build_object('status','PASS','execution_id',e,'process_id',p,'source_url',u,
            'media_type','application/xml','body_bytes',octet_length(data),
            'body_sha256',CASE WHEN i=3 THEN repeat('0',64) ELSE encode(sha256(data),'hex') END,
            'body_base64',replace(encode(data,'base64'),E'\n',''),
            'retrieved_at',to_char((t+i*interval '1 second') AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));
        IF i=4 THEN
            -- Make a distinct valid capture, then force a conflict in event insertion.
            changed_data:=convert_to(replace(convert_from(data,'UTF8'),'>4.25<','>4.26<'),'UTF8');
            receipt:=receipt || jsonb_build_object('body_bytes',octet_length(changed_data),
                'body_sha256',encode(sha256(changed_data),'hex'),
                'body_base64',replace(encode(changed_data,'base64'),E'\n',''));
            -- Force an event uniqueness collision using another execution's request.
            other_id:=gen_random_uuid();
            INSERT INTO investment_os_internal.br_control_execution_v1
                (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at,claimed_at)
            VALUES(other_id,p,t-interval '5 days',91005,encode(sha256(convert_to(other_id::text,'UTF8')),'hex'),
                t-interval '2 seconds',t+interval '2 minutes',t-interval '1 second');
            INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1
                (execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,retrieved_at)
            VALUES(other_id,91004,first_id,encode(sha256(data),'hex'),'ORIGINAL_HTTP_BYTES',t);
        END IF;
        INSERT INTO net._http_response VALUES(91000+i,200,false,NULL,t,receipt::text);
        IF i=4 THEN
            BEGIN
                PERFORM investment_os_internal.br_control_finalize_execution_v3(e);
                RAISE EXCEPTION 'G2_COLLISION_ACCEPTED';
            EXCEPTION WHEN unique_violation THEN NULL;
            END;
            IF NOT EXISTS(SELECT 1 FROM investment_os_internal.br_control_execution_v1
                WHERE execution_id=e AND state='REQUESTED' AND result_ref IS NULL)
                OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=e)
            THEN RAISE EXCEPTION 'G2_COLLISION_ROLLBACK'; END IF;
        ELSE
            out:=investment_os_internal.br_control_finalize_execution_v3(e);
            IF i=3 THEN
                IF out->>'status' IS DISTINCT FROM 'FAILED'
                    OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=e)
                THEN RAISE EXCEPTION 'G2_INVALID_RESPONSE'; END IF;
            ELSE
                c:=(out->>'result_ref')::uuid;
                IF i=1 THEN first_id:=c; END IF;
                IF out->>'status' IS DISTINCT FROM 'SUCCEEDED' OR c IS DISTINCT FROM first_id
                    OR out IS DISTINCT FROM investment_os_internal.br_control_finalize_execution_v3(e)
                    OR NOT EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1
                        WHERE execution_id=e AND control_request_id=91000+i AND capture_id=c
                        AND response_sha256=encode(sha256(data),'hex') AND response_hash_basis='ORIGINAL_HTTP_BYTES'
                        AND retrieved_at=t+i*interval '1 second')
                THEN RAISE EXCEPTION 'G2_EVENT_PARITY'; END IF;
            END IF;
        END IF;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>baseline+1
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>prior_events+3
        OR has_function_privilege('anon',sig,'EXECUTE')
        OR has_function_privilege('authenticated',sig,'EXECUTE')
        OR has_function_privilege('service_role',sig,'EXECUTE')
    THEN RAISE EXCEPTION 'G2_COUNTS_OR_ACL'; END IF;
    DELETE FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE control_request_id BETWEEN 91001 AND 91005;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE request_id BETWEEN 91001 AND 91005;
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=first_id;
    DELETE FROM net._http_response WHERE id BETWEEN 91001 AND 91005;
    DELETE FROM vault.decrypted_secrets WHERE name='br_control_treasury_route_v1';
    RAISE NOTICE 'PASS: two execution events, one content capture, invalid response, conflict rollback, replay, ACL';
END;
$test$;
