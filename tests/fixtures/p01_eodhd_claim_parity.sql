-- Exercise exact claim and route SQL on exact shared schema v4.
DO $test$
DECLARE
    eid uuid;
    token text;
    digest text;
    t timestamptz;
    slot_time timestamptz;
    expiry timestamptz;
    day date := (clock_timestamp() AT TIME ZONE 'UTC')::date;
    result jsonb;
    variant int;
    baseline int;
    tickets_before int;
BEGIN
    FOR variant IN 1..10 LOOP
        eid:=gen_random_uuid();
        token:=lpad(variant::text,64,'0');
        digest:=encode(sha256(convert_to(token,'UTF8')),'hex');
        t:=clock_timestamp();
        slot_time:=t;
        expiry:=t+interval '2 minutes';
        IF variant=7 THEN expiry:=t+interval '1 second'; END IF;
        IF variant=8 THEN t:=t-interval '2 minutes'; slot_time:=t;
            expiry:=t+interval '1 minute'; END IF;
        IF variant=9 THEN slot_time:=t-interval '1 day'; END IF;
        INSERT INTO investment_os_internal.br_control_execution_v1
            (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
        VALUES(eid,'B.EODHD.IUIT.001',slot_time,variant,digest,t,expiry);
        UPDATE public.p01_quota_mode SET mode=CASE variant
            WHEN 5 THEN 'WRONG_DAY' WHEN 7 THEN 'DELAY'
            WHEN 10 THEN 'REFUSE_AFTER_WRITE' ELSE 'NORMAL' END;
        IF variant=3 THEN UPDATE investment_os_internal.eodhd_series_gate
            SET status='HOLD' WHERE provider_symbol='IUIT.LSE'; END IF;
        IF variant=4 THEN UPDATE investment_os_internal.eodhd_quota_daily
            SET reserved_calls=20; END IF;
        IF variant=6 THEN INSERT INTO investment_os_internal.eodhd_capture_transport_tickets_v1
            VALUES(digest,'IUIT',t,t+interval '1 minute',t); END IF;
        SELECT coalesce(max(reserved_calls),0) INTO baseline
        FROM investment_os_internal.eodhd_quota_daily WHERE quota_date=day;
        SELECT count(*) INTO tickets_before
        FROM investment_os_internal.eodhd_capture_transport_tickets_v1;
        result:=investment_os_internal.br_eodhd_claim_and_reserve_v1(
            eid,CASE WHEN variant=2 THEN repeat('f',64) ELSE token END);
        IF variant=1 THEN
            IF result->'allowed' IS DISTINCT FROM 'true'::jsonb
                OR result->>'reserved_calls' IS DISTINCT FROM '2'
                OR result->>'symbol' IS DISTINCT FROM 'IUIT.LSE'
                OR (SELECT reserved_calls FROM investment_os_internal.eodhd_quota_daily
                    WHERE quota_date=day) IS DISTINCT FROM 2
                OR NOT EXISTS(SELECT 1 FROM investment_os_internal.br_control_execution_v1 x
                    JOIN investment_os_internal.eodhd_capture_transport_tickets_v1 k
                        ON k.token_hash=x.claim_sha256
                    WHERE x.execution_id=eid AND x.claimed_at=k.claimed_at
                        AND k.issued_at=x.claimed_at AND k.ticker='IUIT')
            THEN RAISE EXCEPTION 'claim success mismatch'; END IF;
            IF investment_os_internal.br_eodhd_claim_and_reserve_v1(eid,token)->'allowed'
                IS DISTINCT FROM 'false'::jsonb
                OR (SELECT reserved_calls FROM investment_os_internal.eodhd_quota_daily
                    WHERE quota_date=day) IS DISTINCT FROM 2
            THEN RAISE EXCEPTION 'claim replay'; END IF;
        ELSE
            IF result->'allowed' IS DISTINCT FROM 'false'::jsonb
                OR EXISTS(SELECT 1 FROM investment_os_internal.br_control_execution_v1
                    WHERE execution_id=eid AND claimed_at IS NOT NULL)
                OR (SELECT coalesce(max(reserved_calls),0)
                    FROM investment_os_internal.eodhd_quota_daily WHERE quota_date=day)
                    IS DISTINCT FROM baseline
                OR (SELECT count(*) FROM investment_os_internal.eodhd_capture_transport_tickets_v1)
                    IS DISTINCT FROM tickets_before
            THEN RAISE EXCEPTION 'claim rollback mismatch variant %',variant; END IF;
        END IF;
        IF variant=3 THEN UPDATE investment_os_internal.eodhd_series_gate
            SET status='APPROVED' WHERE provider_symbol='IUIT.LSE'; END IF;
        IF variant=4 THEN UPDATE investment_os_internal.eodhd_quota_daily
            SET reserved_calls=2; END IF;
        IF variant=6 THEN DELETE FROM investment_os_internal.eodhd_capture_transport_tickets_v1 k
            WHERE k.token_hash=digest; END IF;
    END LOOP;
    IF EXISTS(SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_function_privilege(r,'investment_os_internal.br_eodhd_claim_and_reserve_v1(uuid,text)','EXECUTE'))
        THEN RAISE EXCEPTION 'claim client ACL'; END IF;
END;
$test$;
