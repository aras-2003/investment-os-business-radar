-- Current-day direct terminal result only; no queued HTTP response and no source call.
CREATE FUNCTION investment_os_internal.br_eodhd_reconcile_iuit_v1(p_time timestamptz)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    e record;
    terminal jsonb;
    decoded jsonb;
    selected jsonb;
    proof jsonb;
BEGIN
    IF p_time IS NULL OR NOT isfinite(p_time) THEN
        RETURN jsonb_build_object('status','BLOCKED_CONFIGURATION');
    END IF;
    IF NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.scheduler',0))
        OR NOT pg_try_advisory_xact_lock(hashtextextended('B.EODHD.IUIT.001',0))
        THEN RETURN jsonb_build_object('status','BUSY'); END IF;
    SELECT x.execution_id,b.body,b.body_sha256,(x.slot_at AT TIME ZONE 'UTC')::date-1 AS target
    INTO e FROM investment_os_internal.br_control_execution_v1 x
    LEFT JOIN investment_os_internal.br_bronze_retrieval_event_v1 r USING(execution_id)
    LEFT JOIN investment_os_internal.br_bronze_capture_v1 b ON b.capture_id=r.capture_id
    WHERE x.process_id='B.EODHD.IUIT.001' AND x.state='SUCCEEDED'
        AND (x.slot_at AT TIME ZONE 'UTC')::date=(p_time AT TIME ZONE 'UTC')::date
        AND NOT EXISTS (SELECT 1 FROM investment_os_internal.br_eodhd_current_result_v1 s
            WHERE s.execution_id=x.execution_id)
    ORDER BY x.finished_at,x.execution_id LIMIT 1;
    IF NOT FOUND THEN RETURN jsonb_build_object('status','IDLE'); END IF;
    IF investment_os_internal.br_eodhd_approved_route_v1('B.EODHD.IUIT.001')->'authorized'
        IS DISTINCT FROM 'true'::jsonb THEN
        RETURN jsonb_build_object('status','BLOCKED_AUTHORIZATION');
    END IF;
    BEGIN
        terminal := investment_os_internal.br_eodhd_finalize_direct_v1(e.execution_id,NULL,NULL);
        IF terminal->>'status' IS DISTINCT FROM 'ALREADY_RECORDED' THEN
            RAISE EXCEPTION 'EODHD_DIRECT_TERMINAL';
        END IF;
        decoded := investment_os_internal.br_bronze_eodhd_decode_close_v1(e.body,e.body_sha256,
            investment_os_internal.eodhd_expected_sessions_v1('IUIT.LSE',e.target-364,e.target));
        IF decoded->>'status' IS DISTINCT FROM 'DECODED_NOT_QUALIFIED' THEN
            RAISE EXCEPTION 'EODHD_DIRECT_DECODE';
        END IF;
        selected := jsonb_build_object('DR_SCOPE_ETF_DAILY_CLOSE_RAW',decoded->'raw_rows',
            'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',decoded->'adjusted_rows');
        proof := investment_os_internal.br_silver_eodhd_publish_event_v1(e.execution_id,selected);
        IF proof->>'status' NOT IN ('VERIFIED_WRITTEN','VERIFIED_NO_CHANGE','ALREADY_RECORDED')
            OR proof->>'status' IS NULL THEN RAISE EXCEPTION 'EODHD_DIRECT_SILVER'; END IF;
        RETURN proof;
    EXCEPTION WHEN data_exception OR integrity_constraint_violation OR raise_exception
        OR no_data_found OR too_many_rows THEN
        RETURN jsonb_build_object('status','BLOCKED_SILVER','execution_id',e.execution_id);
    END;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_eodhd_reconcile_iuit_v1(timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
