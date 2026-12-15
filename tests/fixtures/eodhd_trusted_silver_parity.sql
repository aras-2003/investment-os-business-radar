-- Run in a new transaction after the synthetic Bronze finalizer fixture commits.
DO $test$
DECLARE
    e record;
    selected jsonb;
    decoded jsonb;
    proof jsonb;
    original_retrieved timestamptz;
    original_available timestamptz;
    n int;
    seen int := 0;
    rejected boolean;
    route_config text;
    failed_constraint text;
BEGIN
    FOR e IN
        SELECT x.execution_id,x.request_id,x.finished_at,b.body,b.body_sha256,a.recorded_at,a.retrieved_at,
            (a.retrieved_at AT TIME ZONE 'UTC')::date-1 AS target
        FROM investment_os_internal.br_control_execution_v1 x
        JOIN investment_os_internal.br_bronze_retrieval_event_v1 a USING(execution_id)
        JOIN investment_os_internal.br_bronze_capture_v1 b ON b.capture_id=a.capture_id
        WHERE x.state='SUCCEEDED' ORDER BY x.request_id
    LOOP
        seen := seen+1;
        IF statement_timestamp()<e.finished_at OR e.finished_at<e.recorded_at
            THEN RAISE EXCEPTION 'real statement boundary'; END IF;
        decoded := investment_os_internal.br_bronze_eodhd_decode_close_v1(e.body,e.body_sha256,
            investment_os_internal.eodhd_expected_sessions_v1('IUIT.LSE',e.target-364,e.target));
        selected := jsonb_build_object('DR_SCOPE_ETF_DAILY_CLOSE_RAW',decoded->'raw_rows',
            'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',decoded->'adjusted_rows');
        n := (decoded->>'session_count')::int;
        IF investment_os_internal.br_silver_eodhd_prepare_event_v1(
            e.execution_id,e.finished_at-interval '1 microsecond',selected) IS NOT NULL
            THEN RAISE EXCEPTION 'premature PIT'; END IF;
        IF investment_os_internal.br_silver_eodhd_prepare_event_v1(
            e.execution_id,'infinity',selected) IS NOT NULL THEN RAISE EXCEPTION 'infinite cutoff'; END IF;
        -- The actual terminal guard must reject a mutation, not be disabled for the fixture.
        rejected := false;
        BEGIN
            UPDATE investment_os_internal.br_control_execution_v1 SET process_id='B.EODHD.CLD.001'
                WHERE execution_id=e.execution_id;
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'EODHD_EXECUTION_IMMUTABLE' THEN RAISE; END IF;
            rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'terminal process mutation accepted'; END IF;
        -- Synthetic authority only; restore the exact original bytes after rejection.
        SELECT decrypted_secret INTO STRICT route_config FROM vault.decrypted_secrets
            WHERE name='br_control_eodhd_route_iuit_v1';
        UPDATE vault.decrypted_secrets
            SET decrypted_secret=(route_config::jsonb||'{"raw_retention_approved":false}')::text
            WHERE name='br_control_eodhd_route_iuit_v1';
        IF investment_os_internal.br_silver_eodhd_prepare_event_v1(
            e.execution_id,statement_timestamp(),selected) IS NOT NULL THEN RAISE EXCEPTION 'revoked route'; END IF;
        UPDATE vault.decrypted_secrets SET decrypted_secret=route_config
            WHERE name='br_control_eodhd_route_iuit_v1';
        rejected := false;
        BEGIN
            PERFORM investment_os_internal.br_silver_eodhd_publish_event_v1(e.execution_id,'{}'::jsonb);
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM<>'EODHD_EVENT_PREPARE_REJECTED' THEN RAISE; END IF;
            rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'wrong selected'; END IF;
        IF seen=1 THEN
            -- Fail only at the final result insert, after the existing writer and verifier.
            ALTER TABLE investment_os_internal.br_eodhd_current_result_v1
                ADD CONSTRAINT fixture_force_result_failure CHECK (false);
            rejected := false;
            BEGIN
                PERFORM investment_os_internal.br_silver_eodhd_publish_event_v1(e.execution_id,selected);
            EXCEPTION WHEN check_violation THEN
                GET STACKED DIAGNOSTICS failed_constraint = CONSTRAINT_NAME;
                IF failed_constraint<>'fixture_force_result_failure' THEN RAISE; END IF;
                rejected := true;
            END;
            ALTER TABLE investment_os_internal.br_eodhd_current_result_v1
                DROP CONSTRAINT fixture_force_result_failure;
            IF NOT rejected
                OR EXISTS(SELECT 1 FROM investment_os_internal.br_eodhd_vintage_receipts)
                OR EXISTS(SELECT 1 FROM public.decision_radar_scoped_raw_facts)
                OR EXISTS(SELECT 1 FROM public.decision_radar_ingestion_receipts)
                OR EXISTS(SELECT 1 FROM investment_os_internal.br_eodhd_current_result_v1)
                OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>1
                OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>2
            THEN RAISE EXCEPTION 'late result failure did not roll back entire Silver publication'; END IF;
        END IF;
        proof := investment_os_internal.br_silver_eodhd_publish_event_v1(e.execution_id,selected);
        IF seen=1 THEN
            IF proof->>'status' IS DISTINCT FROM 'VERIFIED_WRITTEN'
                OR (proof->>'facts_written')::int IS DISTINCT FROM n*2
                THEN RAISE EXCEPTION 'first write %',proof->>'status'; END IF;
            original_retrieved := e.retrieved_at;
            SELECT max(recorded_at) INTO original_available FROM investment_os_internal.eodhd_vintage_receipts;
        ELSE
            IF proof->>'status' IS DISTINCT FROM 'VERIFIED_NO_CHANGE'
                OR (proof->>'facts_written')::int IS DISTINCT FROM 0
                OR (proof#>>'{series,DR_SCOPE_ETF_DAILY_CLOSE_RAW,original_retrieved_at}')::timestamptz
                    IS DISTINCT FROM original_retrieved
                OR (SELECT max(recorded_at) FROM investment_os_internal.eodhd_vintage_receipts)
                    IS DISTINCT FROM original_available
                THEN RAISE EXCEPTION 'no-change %',proof->>'status'; END IF;
        END IF;
        proof := investment_os_internal.br_silver_eodhd_publish_event_v1(e.execution_id,selected);
        IF proof->>'status' IS DISTINCT FROM 'ALREADY_RECORDED'
            OR (proof->>'facts_written')::int IS DISTINCT FROM 0 THEN RAISE EXCEPTION 'same-event replay'; END IF;
    END LOOP;
    IF seen<>2 OR (SELECT count(*) FROM public.decision_radar_scoped_raw_facts)<>n*2
        OR (SELECT count(*) FROM investment_os_internal.eodhd_vintage_receipts)<>2
        OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts)<>2
        OR (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1)<>2
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>1
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>2
        THEN RAISE EXCEPTION 'final cardinality'; END IF;
    IF EXISTS (SELECT 1 FROM public.decision_radar_scoped_raw_facts
        WHERE observed_value<>11 OR retrieved_at IS DISTINCT FROM original_retrieved)
        THEN RAISE EXCEPTION 'canonical parity'; END IF;
END;
$test$;
