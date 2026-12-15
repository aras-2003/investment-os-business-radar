-- Synthetic only; run after exact shared schemas, finalizer fixtures and prepare function.
-- Execute in a separate SQL statement after finalization. Never disable a real terminal guard.
DO $test$
DECLARE
    e record;
    selected jsonb;
    decoded jsonb;
    prepared jsonb;
    cfg text;
    rejected boolean;
    seen int := 0;
    signature text := 'investment_os_internal.br_silver_eodhd_prepare_event_v1(uuid,timestamptz,jsonb)';
BEGIN
    SELECT decrypted_secret INTO STRICT cfg FROM vault.decrypted_secrets
        WHERE name='br_control_eodhd_route_iuit_v1';
    FOR e IN
        SELECT x.execution_id,x.finished_at,x.slot_at,a.retrieved_at,a.recorded_at,
            a.capture_id,b.body,b.body_sha256
        FROM investment_os_internal.br_control_execution_v1 x
        JOIN investment_os_internal.br_bronze_retrieval_event_v1 a USING(execution_id)
        JOIN investment_os_internal.br_bronze_capture_v1 b ON b.capture_id=a.capture_id
        WHERE x.state='SUCCEEDED' ORDER BY x.request_id
    LOOP
        seen := seen+1;
        decoded := investment_os_internal.br_bronze_eodhd_decode_close_v1(e.body,e.body_sha256,
            investment_os_internal.eodhd_expected_sessions_v1('IUIT.LSE',
                (e.slot_at AT TIME ZONE 'UTC')::date-365,(e.slot_at AT TIME ZONE 'UTC')::date-1));
        selected := jsonb_build_object('DR_SCOPE_ETF_DAILY_CLOSE_RAW',decoded->'raw_rows',
            'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',decoded->'adjusted_rows');
        prepared := investment_os_internal.br_silver_eodhd_prepare_event_v1(
            e.execution_id,statement_timestamp(),selected);
        IF prepared->>'status' IS DISTINCT FROM 'READY_FOR_EXISTING_QUALIFICATION_NOT_PUBLISHED'
            OR prepared->>'execution_id' IS DISTINCT FROM e.execution_id::text
            OR prepared->>'capture_id' IS DISTINCT FROM e.capture_id::text
            OR prepared->>'body_sha256' IS DISTINCT FROM e.body_sha256
            OR (prepared->>'retrieved_at')::timestamptz IS DISTINCT FROM e.retrieved_at
            OR (prepared->>'recorded_at')::timestamptz IS DISTINCT FROM e.recorded_at
            OR (prepared->>'window_start')::date IS DISTINCT FROM (e.slot_at AT TIME ZONE 'UTC')::date-365
            OR (prepared->>'window_end')::date IS DISTINCT FROM (e.slot_at AT TIME ZONE 'UTC')::date-1
            OR prepared->'series' IS DISTINCT FROM selected
            OR prepared->>'raw_sha256' IS DISTINCT FROM decoded->>'raw_sha256'
            OR prepared->>'adjusted_sha256' IS DISTINCT FROM decoded->>'adjusted_sha256'
        THEN RAISE EXCEPTION 'prepared event provenance'; END IF;
        IF investment_os_internal.br_silver_eodhd_prepare_event_v1(
            e.execution_id,e.finished_at-interval '1 microsecond',selected) IS NOT NULL
            OR investment_os_internal.br_silver_eodhd_prepare_event_v1(
                e.execution_id,'infinity',selected) IS NOT NULL
            OR investment_os_internal.br_silver_eodhd_prepare_event_v1(
                e.execution_id,statement_timestamp()+interval '1 second',selected) IS NOT NULL
            OR investment_os_internal.br_silver_eodhd_prepare_event_v1(
                e.execution_id,statement_timestamp(),'{}'::jsonb) IS NOT NULL
            OR investment_os_internal.br_silver_eodhd_prepare_event_v1(
                e.execution_id,statement_timestamp(),NULL) IS NOT NULL
        THEN RAISE EXCEPTION 'invalid cutoff or selected pair'; END IF;
        rejected := false;
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1 SET process_id='B.EODHD.CLD.001'
                WHERE execution_id=e.execution_id;
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'EODHD_EXECUTION_IMMUTABLE' THEN RAISE; END IF;
            rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'terminal identity changed'; END IF;
        UPDATE vault.decrypted_secrets
            SET decrypted_secret=(cfg::jsonb||'{"raw_retention_approved":false}')::text
            WHERE name='br_control_eodhd_route_iuit_v1';
        IF investment_os_internal.br_silver_eodhd_prepare_event_v1(
            e.execution_id,statement_timestamp(),selected) IS NOT NULL
        THEN RAISE EXCEPTION 'revoked authority accepted'; END IF;
        UPDATE vault.decrypted_secrets SET decrypted_secret=cfg
            WHERE name='br_control_eodhd_route_iuit_v1';
    END LOOP;
    IF seen<>2 OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>1
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>2
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_control_execution_v1 x
            WHERE x.state<>'SUCCEEDED' AND investment_os_internal.br_silver_eodhd_prepare_event_v1(
                x.execution_id,statement_timestamp(),'{}'::jsonb) IS NOT NULL)
        OR investment_os_internal.br_silver_eodhd_prepare_event_v1(
            gen_random_uuid(),statement_timestamp(),'{}'::jsonb) IS NOT NULL
        OR EXISTS(SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
            WHERE has_function_privilege(r,signature,'EXECUTE'))
    THEN RAISE EXCEPTION 'prepare cardinality, terminal rejection or ACL'; END IF;
END;
$test$;
