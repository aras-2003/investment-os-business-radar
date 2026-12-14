-- TEST-only composition: success path; batch disposition and transport failure settlement are separate.
CREATE OR REPLACE FUNCTION investment_os_internal.br_control_finalize_etfiq_page_v1(p_execution_id uuid)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    e record;
    response jsonb;
    outcome jsonb;
    expected int;
    completed_at timestamptz;
BEGIN
    IF p_execution_id IS NULL THEN RAISE EXCEPTION 'ETFIQ_FINALIZE_INPUT'; END IF;
    -- Match the existing dispatcher/capture lock order; never add a scheduler.
    PERFORM pg_advisory_xact_lock(hashtextextended('radar_runtime.etfiq_tick_v1',0));
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id AND transport_kind='DIRECT_ETFIQ_PAGE' FOR UPDATE;
    IF e.state<>'REQUESTED' THEN
        IF e.state='SUCCEEDED' AND NOT EXISTS (
            SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 r
            WHERE r.execution_id=e.execution_id AND r.control_request_id=e.request_id
                AND r.capture_id=e.result_ref AND r.response_hash_basis='DECODED_HTTP_TEXT_UTF8'
        ) THEN RAISE EXCEPTION 'ETFIQ_FINALIZE_TERMINAL_EVENT'; END IF;
        RETURN jsonb_build_object('status','ALREADY_TERMINAL','state',e.state,
            'execution_id',e.execution_id,'capture_id',e.result_ref,'reason',e.reason);
    END IF;
    response:=investment_os_internal.br_bronze_etfiq_capture_reserved_v1(p_execution_id);
    IF response->>'status'='ALREADY_RECORDED' THEN
        RAISE EXCEPTION 'ETFIQ_FINALIZE_PARTIAL_PRIOR';
    END IF;
    IF response->>'status' IS DISTINCT FROM 'CAPTURED' THEN
        -- No false terminal success or failure attempt; batch settlement owns these outcomes.
        RETURN jsonb_build_object('status','NOT_FINALIZED','execution_id',p_execution_id,
            'transport_status',response->>'status');
    END IF;
    SELECT count(DISTINCT j->>'indicator_code') INTO expected FROM jsonb_array_elements(response->'targets') j;
    outcome:=investment_os_internal.br_silver_etfiq_write_event_v1(p_execution_id,response->'targets');
    IF expected NOT BETWEEN 1 AND 55 OR outcome->>'status' IS DISTINCT FROM 'RECORDED'
        OR (outcome->>'receipts')::int IS DISTINCT FROM expected
        OR ((outcome->>'saved')::int+(outcome->>'no_new')::int+(outcome->>'failed')::int)
            IS DISTINCT FROM expected
        OR (outcome->>'inserted')::int IS DISTINCT FROM (outcome->>'saved')::int
    THEN RAISE EXCEPTION 'ETFIQ_FINALIZE_RECEIPT_COUNT'; END IF;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=(response->>'capture_id')::uuid
    WHERE execution_id=p_execution_id
    RETURNING finished_at INTO STRICT completed_at;
    IF completed_at>=e.expires_at-interval '1 minute' THEN
        RAISE EXCEPTION USING ERRCODE='P0201', MESSAGE='ETFIQ_PAGE_SETTLEMENT_RESERVE';
    END IF;
    RETURN outcome||jsonb_build_object('status','FINALIZED','execution_id',p_execution_id,
        'capture_id',response->>'capture_id','state','SUCCEEDED');
EXCEPTION WHEN SQLSTATE 'P0201' THEN
    -- Subtransaction rolls back capture, event, facts and success receipts.
    RETURN jsonb_build_object('status','NOT_FINALIZED','execution_id',p_execution_id,
        'transport_status','RESPONSE_EXPIRED');
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_finalize_etfiq_page_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
